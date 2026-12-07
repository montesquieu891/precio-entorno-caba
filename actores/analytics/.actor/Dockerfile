# Actor de Analytics (ETL, EDA e inferencia). Contexto de construcción: la raíz de los archivos subidos,
# que es esta carpeta (`actores/analytics/`) más los dos módulos compartidos del contrato de avisos.
FROM apify/actor-python:3.13

COPY .actor/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Contrato de avisos compartido con el resto de Lüga: validación del importador y rasgos de la descripción.
COPY precio_entorno/__init__.py precio_entorno/importing.py precio_entorno/descripcion.py ./precio_entorno/
# El Actor: main.py orquesta y src/ tiene la lógica y los artefactos ya hechos (modelo y delitos por barrio).
# Nada de entrenamiento, ni datos crudos, ni el .env.
COPY main.py ./
COPY src ./src

ENV PYTHONUTF8=1
CMD ["python", "main.py"]
