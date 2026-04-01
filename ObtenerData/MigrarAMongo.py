import json
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

# Cargar variables de entorno desde .env (está en la raíz del proyecto)
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

MONGO_URI = os.getenv("MONGO_URI")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME")

if not MONGO_URI or not MONGO_DB_NAME:
    raise ValueError("Faltan variables MONGO_URI o MONGO_DB_NAME en el .env")

# Ruta al JSON
json_path = Path(__file__).resolve().parent / "campeones_historico.json"

with open(json_path, encoding="utf-8") as f:
    data = json.load(f)

registros = data.get("registros", [])
total = data.get("total_registros", len(registros))

print(f"📂 JSON cargado: {total} registros encontrados")

# Conectar a MongoDB
client = MongoClient(MONGO_URI)
db = client[MONGO_DB_NAME]
collection = db["campeones_historico"]

# Limpiar colección antes de insertar (evitar duplicados en re-ejecuciones)
existing = collection.count_documents({})
if existing > 0:
    print(f"⚠️  La colección ya contiene {existing} documentos. Limpiando antes de insertar...")
    collection.delete_many({})

# Insertar todos los registros
result = collection.insert_many(registros)

print(f"✅ Migración completada exitosamente.")
print(f"   Base de datos : {MONGO_DB_NAME}")
print(f"   Colección     : campeones_historico")
print(f"   Documentos insertados: {len(result.inserted_ids)}")

client.close()
