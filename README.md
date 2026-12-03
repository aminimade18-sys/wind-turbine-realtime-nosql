# Real-Time Wind Turbine Monitoring

## Project Overview

A near-real-time Big Data and NoSQL pipeline designed
to collect, process, store and visualize simulated
wind turbine sensor data.

The project monitors three wind turbines:
T101, T102 and T103.

## Architecture

```mermaid
graph TD
    T101[Turbine T101] --> MQTT
    T102[Turbine T102] --> MQTT
    T103[Turbine T103] --> MQTT
    MQTT[Mosquitto MQTT Broker] --> Receiver
    Receiver[MQTT Receiver] --> Cleaner
    Cleaner[Data Cleaning] --> Redis
    Redis[Redis Streams] --> Consumer
    Consumer[MongoDB Consumer] --> MongoDB
    MongoDB --> Dashboard[Streamlit Dashboard]
```

## Technologies

- Python
- MQTT / Eclipse Mosquitto
- Redis Streams
- MongoDB
- Docker and Docker Compose
- Pandas and NumPy
- Streamlit and Plotly
- Matplotlib

## Key Features

- Simulation of three wind turbines.
- Near-real-time data ingestion using MQTT.
- Data cleaning and normalization.
- Stream processing with Redis Streams.
- Persistent storage in MongoDB.
- Interactive monitoring dashboard.
- Turbine activity and anomaly monitoring.
- Historical data analysis.

## Dashboard

The dashboard provides five main analyses:

1. Wind speed monitoring.
2. Wind speed and power relationship.
3. Simulated cumulative energy.
4. Anomaly detection.
5. Turbine activity monitoring.

## Installation

### Prerequisites

- Python 3.11
- Docker Desktop
- Eclipse Mosquitto
- Git

### Clone the repository

```bash
git clone https://github.com/aminimade18-sys/wind-turbine-realtime-nosql.git
cd wind-turbine-realtime-nosql
```

### Install Python dependencies

```bash
python -m pip install -r requirements.txt
```

### Start the databases

```bash
docker compose up -d
```

Start the local Mosquitto broker on port 1883.

### Start the data pipeline

Run each command in a separate terminal:

```bash
python mqtt_receiver.py
```

```bash
python mongo_consumer.py
```

```bash
python Turibne_101_Data_Generator.py
```

```bash
python Turibne_102_Data_Generator.py
```

```bash
python Turibne_103_Data_Generator.py
```

### Launch the dashboard

```bash
python -m streamlit run dashboard.py
```

Open http://localhost:8501

## Data Analysis

### Wind Speed

![Wind Speed](analyses/graphiques/vent_par_heure.png)

### Wind Speed and Power

![Power](analyses/graphiques/relation_vent_puissance.png)

### Simulated Energy

![Energy](analyses/graphiques/energie_totale.png)

### Anomaly Detection

![Anomalies](analyses/graphiques/taux_anomalies.png)

## Limitations

- Sensor data is simulated.
- Energy values are simulation-based estimates.
- The infrastructure is designed for local development.
- Production security and high availability are future improvements.

## Future Improvements

- Distributed deployment.
- MongoDB replica sets.
- Cloud deployment.
- Predictive maintenance using Machine Learning.

## Author

Mohamed Amine Imade

Artificial Intelligence and Big Data Development Student

CMC Casablanca-Settat, Morocco

GitHub: https://github.com/aminimade18-sys
