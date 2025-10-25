@echo off
title Game Launcher

echo Project startup
echo.

echo Server startup
start "Game Server" python.exe server.py


echo Client 1 startup
start "Game Client 1" python.exe client.py


echo Client 2 startup
start "Game Client 2" python.exe client.py

echo Startup complete
echo.
echo Server: localhost:8001
pause