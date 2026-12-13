' Ejecuta un .cmd sin ventana y espera a que termine. Lo usan las tareas programadas del proyecto:
' con una consola visible, cerrarla por error cortaba la captura a mitad de camino (09/12 y 11/12/2026).
' Uso: wscript.exe //B //NoLogo scripts\sin-ventana.vbs "C:\ruta\al\script.cmd"
' Devuelve el codigo de salida del .cmd, para que el Programador de tareas lo registre.
Option Explicit
Dim shell
If WScript.Arguments.Count <> 1 Then WScript.Quit 2
Set shell = CreateObject("WScript.Shell")
WScript.Quit shell.Run("cmd.exe /c """ & WScript.Arguments(0) & """", 0, True)
