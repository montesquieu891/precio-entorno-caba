@echo off
rem Actualizacion periodica de avisos de venta y de alquiler.
rem Una vez por semana (--barrido-cada-dias 7) recorre los sitios completos para detectar bajas.
rem La ejecuta la tarea "PrecioEntornoCABA\Actualizar avisos".
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PY="C:\Users\Usuario\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe"
if not exist data\local mkdir data\local
echo ===== %date% %time% venta >> data\local\actualizar.log
set INFERENCIA=
if exist actores\analytics\src\modelo\modelo.joblib set INFERENCIA=--inferencia
%PY% -m precio_entorno.actualizar --operacion venta --autorizacion-confirmada --barrido-cada-dias 7 %INFERENCIA% >> data\local\actualizar.log 2>&1
rem Ciclo del modelo: si hay 300 avisos nuevos o mas, entrena un retador y lo compara con el publicado.
rem Si gana, queda como candidato en data\processed\inferencia\candidatos; publicarlo es manual.
echo ===== %date% %time% ciclo del modelo >> data\local\actualizar.log
%PY% -m entrenamiento.ciclo >> data\local\actualizar.log 2>&1
echo ===== %date% %time% cotizaciones del BCRA >> data\local\actualizar.log
if exist data\raw\bcra-cotizaciones\usd-oficial.json %PY% -m entrenamiento.cotizaciones >> data\local\actualizar.log 2>&1
echo ===== %date% %time% alquiler >> data\local\actualizar.log
set INFERENCIA_ALQUILER=
if exist data\processed\inferencia-alquiler\modelo.joblib set INFERENCIA_ALQUILER=--inferencia
if exist data\local\real-alquiler.sqlite3 %PY% -m precio_entorno.actualizar --operacion alquiler --autorizacion-confirmada --barrido-cada-dias 7 %INFERENCIA_ALQUILER% >> data\local\actualizar.log 2>&1
echo ===== %date% %time% ciclo del modelo de alquiler >> data\local\actualizar.log
if exist data\processed\inferencia-alquiler\modelo.joblib %PY% -m entrenamiento.ciclo --operacion alquiler >> data\local\actualizar.log 2>&1
rem Chequeo de salud: avisa al equipo si la captura no corre o un escenario de Make se apago.
echo ===== %date% %time% salud >> data\local\actualizar.log
%PY% -m precio_entorno.salud --avisar >> data\local\actualizar.log 2>&1
