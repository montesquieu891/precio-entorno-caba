# Crea o actualiza la tarea de captura de avisos (venta y alquiler), cada 2 dias a las 9:00.
# La hora es la del reloj de Windows, que tiene que estar en "Argentina Standard Time".
# Uso: powershell -ExecutionPolicy Bypass -File scripts\programar-actualizar.ps1
#
# Por que asi (12/12/2026):
# - Corre sin ventana (scripts\sin-ventana.vbs). Con una consola visible, cerrarla cortaba la captura
#   a mitad de camino: el 09/12 en alquiler y el 11/12 a los 3 segundos de empezar (codigo 0xC000013A).
# - Si la computadora estaba apagada a las 9:00, corre apenas se pueda. Antes esa corrida se perdia:
#   7 de las 17 corridas previstas entre el 09/11 y el 11/12 no llegaron a empezar.
# - Espera a que haya red: sin red, la captura falla por completo.
# La salida sigue yendo a data\local\actualizar.log, y salud.py avisa si la captura deja de correr.

$zona = (Get-TimeZone).Id
if ($zona -ne 'Argentina Standard Time') {
    Write-Warning "El reloj de Windows esta en '$zona'. La tarea correria a las 9:00 de esa zona, no de Buenos Aires."
}

$raiz = Split-Path $PSScriptRoot -Parent
$lanzador = Join-Path $PSScriptRoot 'sin-ventana.vbs'
$script = Join-Path $PSScriptRoot 'actualizar.cmd'
$accion = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\wscript.exe" `
    -Argument "//B //NoLogo `"$lanzador`" `"$script`"" -WorkingDirectory $raiz
# Cada 2 dias desde el 07/11/2026, para no correr el calendario de las capturas anteriores.
$disparador = New-ScheduledTaskTrigger -Daily -DaysInterval 2 -At ([datetime]'2026-11-07T09:00:00')
# El barrido semanal y el ciclo de los modelos pueden tardar; 4 horas es un tope holgado.
$opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4) -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskPath '\PrecioEntornoCABA\' -TaskName 'Actualizar avisos' -Action $accion `
    -Trigger $disparador -Settings $opciones -Force `
    -Description 'Captura de avisos de venta y alquiler, ciclo de los modelos y chequeo de salud (scripts\actualizar.cmd).' |
    Select-Object TaskPath, TaskName, State

Get-ScheduledTaskInfo -TaskPath '\PrecioEntornoCABA\' -TaskName 'Actualizar avisos' |
    Select-Object NextRunTime, LastRunTime, LastTaskResult
