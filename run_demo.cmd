@echo off
setlocal
pushd "%~dp0"
py -3.13 reconcile.py
if errorlevel 1 goto failed
py -3.13 -m unittest discover -s tests -v
if errorlevel 1 goto failed
start "" "reports\report.html"
popd
exit /b 0
:failed
echo Run failed. See the error above.
pause
popd
exit /b 1
