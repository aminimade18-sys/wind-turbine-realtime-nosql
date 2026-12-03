"""Consommateur Redis Streams -> MongoDB avec reprise apres panne.

Installation : pip install redis pymongo
Redis Docker : localhost:6380 ; MongoDB Docker : localhost:27018.
"""
import json
import logging
import signal
import time
from datetime import datetime, timezone
import redis
from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6380
MONGO_URI = "mongodb://127.0.0.1:27018/"
DB_NAME = "eolien_db"
COLLECTION_NAME = "measurements"
STREAM = "wind:measurements"
GROUP = "mongo_group"
CONSUMER = "mongo_worker_1"
DEAD_LETTER_STREAM = "wind:measurements:invalid"
RETRY_SECONDS = 3
BLOCK_MS = 3000
BATCH_SIZE = 20
CLAIM_IDLE_MS = 5000

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("mongo_consumer")
running = True


def stop_handler(signum, frame):
    global running
    running = False
    log.info("Arret demande. Fin de la boucle en cours...")


signal.signal(signal.SIGINT, stop_handler)
signal.signal(signal.SIGTERM, stop_handler)

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=15,  # plus long que BLOCK_MS
    health_check_interval=30,
)
mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
collection = mongo_client[DB_NAME][COLLECTION_NAME]


def ensure_connections():
    redis_client.ping()
    mongo_client.admin.command("ping")
    collection.create_index([("redis_id", ASCENDING)], unique=True)
    try:
        redis_client.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
        log.info("Groupe Redis cree : %s", GROUP)
    except redis.exceptions.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    log.info("Redis et MongoDB connectes ; index unique verifie")


def process_message(message_id, fields):
    """True si message traite et acquitte ; False si panne transitoire."""
    raw = fields.get("payload")
    try:
        if raw is None:
            raise ValueError("Champ payload absent")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("JSON attendu : objet")
        document = {
            "redis_id": message_id,
            "turbine_id": data["turbine_id"],
            "row_id": data["row_id"],
            "timestamp": datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")),"received_at": datetime.now(timezone.utc),
            "wind_speed": data.get("wind_speed"),
            "energy_export": data.get("energy_export"),
            "power": data.get("power"),
        }
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        # Enregistrer le message brut dans une file d'erreurs AVANT XACK.
        # Le meme redis_id peut etre rejoue : on verifie d'abord s'il est deja archive.
        try:
            archive_key = f"wind:invalid:archived:{message_id}"
            if not redis_client.exists(archive_key):
                redis_client.xadd(DEAD_LETTER_STREAM, {
                    "original_id": message_id,
                    "payload": raw if raw is not None else "",
                    "error": str(exc),
                })
                redis_client.set(archive_key, "1")
            redis_client.xack(STREAM, GROUP, message_id)
            log.warning("Message invalide archive puis acquitte : %s (%s)", message_id, exc)
            return True
        except redis.exceptions.RedisError as redis_exc:
            log.error("Archivage Redis impossible pour %s : %s", message_id, redis_exc)
            return False

    try:
        # Idempotence : si l'insertion a reussi avant une panne/XACK, pas de doublon.
        collection.update_one(
            {"redis_id": message_id},
            {"$setOnInsert": document},
            upsert=True,
        )
    except PyMongoError as exc:
        log.error("MongoDB indisponible pour %s : %s", message_id, exc)
        return False  # PAS de XACK : Redis conserve le message pending

    redis_client.xack(STREAM, GROUP, message_id)
    log.info("MongoDB OK | %s | row=%s | redis_id=%s", document["turbine_id"], document["row_id"], message_id)
    return True


def recover_pending():
    """Recupere les messages en attente, meme d'un ancien consommateur."""
    cursor = "0-0"
    while running:
        next_cursor, messages, _deleted = redis_client.xautoclaim(
            STREAM, GROUP, CONSUMER,
            min_idle_time=CLAIM_IDLE_MS,
            start_id=cursor,
            count=BATCH_SIZE,
        )
        for message_id, fields in messages:
            if not process_message(message_id, fields):
                return False
        if next_cursor == "0-0":
            return True
        cursor = next_cursor
    return False


def main():
    log.info("Demarrage du consommateur Redis -> MongoDB Docker")
    while running:
        try:
            ensure_connections()
            # Reprendre les messages pending avant les nouveaux messages.
            if not recover_pending():
                time.sleep(RETRY_SECONDS)
                continue
            messages = redis_client.xreadgroup(
                groupname=GROUP,
                consumername=CONSUMER,
                streams={STREAM: ">"},
                count=BATCH_SIZE,
                block=BLOCK_MS,
            )
            for _stream_name, entries in messages:
                for message_id, fields in entries:
                    if not process_message(message_id, fields):
                        break  # reprendra le pending apres reconnexion
        except (redis.exceptions.RedisError, PyMongoError, OSError) as exc:
            log.error("Connexion interrompue : %s. Nouvelle tentative dans %ss", exc, RETRY_SECONDS)
            if running:
                time.sleep(RETRY_SECONDS)
        except KeyboardInterrupt:
            break
    log.info("Consommateur arrete proprement")
    mongo_client.close()
    redis_client.close()


if __name__ == "__main__":
    main()
