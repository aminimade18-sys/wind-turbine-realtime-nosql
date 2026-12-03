
import json
import redis
import paho.mqtt.client as mqtt

from data_cleaner import clean_message

# Configuration MQTT
BROKER = "localhost"
PORT = 1883
TOPIC = "wind/turbine/data/#"

# Configuration Redis
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6380
STREAM_NAME = "wind:measurements"

# Connexion Redis
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    decode_responses=True
)

redis_client.ping()
print("Connexion Redis OK !")


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connecté à Mosquitto !")
        client.subscribe(TOPIC)
        print("En attente des mesures...")
    else:
        print("Erreur MQTT :", reason_code)


def on_message(client, userdata, msg):
    try:
        # 1. Lire le JSON MQTT
        raw_data = json.loads(msg.payload.decode("utf-8"))

        # 2. Nettoyer les données
        cleaned_data = clean_message(raw_data)

        # 3. Convertir en JSON valide
        cleaned_json = json.dumps(
            cleaned_data,
            allow_nan=False
        )

        # 4. Ajouter la mesure au Stream Redis
        message_id = redis_client.xadd(
            STREAM_NAME,
            {"payload": cleaned_json}
        )

        print(
            f"Redis OK | "
            f"{cleaned_data['turbine_id']} | "
            f"row={cleaned_data['row_id']} | "
            f"ID={message_id}"
        )

    except (
        ValueError,
        KeyError,
        TypeError,
        UnicodeDecodeError,
        redis.RedisError
    ) as e:
        print("Erreur de traitement :", e)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)
client.loop_forever()
