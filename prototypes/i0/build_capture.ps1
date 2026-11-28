param([ValidateSet('capture','ocr')][string]$Tool = 'capture', [switch]$FinalProbe, [switch]$DirectedProbe)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$vc = 'D:\Visual Studio 2017\VC\Tools\MSVC\14.16.27023'
$sdk = 'C:\Program Files (x86)\Windows Kits\10'
$version = '10.0.17763.0'
$output = Join-Path $root 'build\i0'
if ($FinalProbe) { $output = Join-Path $root 'build\i0-final' }
if ($DirectedProbe) { $output = Join-Path $root 'build\i0-v3' }
New-Item -ItemType Directory -Force $output | Out-Null
$compileArgs = @('/nologo','/std:c++17','/EHsc','/W4','/O2','/utf-8','/DWIN32_LEAN_AND_MEAN','/DNOMINMAX',
    "/I$vc\include", "/I$sdk\Include\$version\ucrt", "/I$sdk\Include\$version\shared",
    "/I$sdk\Include\$version\um", "/I$sdk\Include\$version\winrt", "/I$sdk\Include\$version\cppwinrt",
    (Join-Path $PSScriptRoot "$Tool.cpp"), "/Fo$output\$Tool.obj", "/Fe$output\$Tool.exe", '/link',
    "/LIBPATH:$vc\lib\x64", "/LIBPATH:$sdk\Lib\$version\ucrt\x64", "/LIBPATH:$sdk\Lib\$version\um\x64",
    'd3d11.lib','dxgi.lib','windowsapp.lib','user32.lib')
& "$vc\bin\Hostx64\x64\cl.exe" @compileArgs
if ($LASTEXITCODE -ne 0) { throw "Capture build failed: $LASTEXITCODE" }
