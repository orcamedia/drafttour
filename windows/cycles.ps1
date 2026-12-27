# Make Cycles, the renderer of Blender, as a small program of its own. Usage: windows/cycles.ps1 [folder]     (dist\cycles without one)
# What mac/cycles.sh does, for 64-bit Windows, and with the same changes to Cycles, from mac/cycles. It draws on an NVIDIA card where there is one, else on the processor.
# Needs PowerShell 7, Visual Studio 2022 or newer with its C++ tools 14.44, CMake, Ninja and Git LFS, 550 MB of downloads and some minutes. 130 MB of that is NVIDIA's compiler, which
# does not stay on this computer and is not passed on: only what it makes of the source of Cycles is.
# Cycles has the Apache 2.0 licence. The rest of Blender is GPL, so the last step makes sure that no file of it was used.
# It works in a new temporary folder and deletes nothing.
# -Which: only say which version of this script and of mac/cycles it is. windows/build.ps1 sees by it whether the program has to be made again.
param([string]$Out = 'dist\cycles', [switch]$Which)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Join-Path $PSScriptRoot '..')
$here = Join-Path (Get-Location) 'mac\cycles'
$text = (@($PSCommandPath) + @(Get-ChildItem $here -File | Sort-Object Name | ForEach-Object FullName) | ForEach-Object { [IO.File]::ReadAllText($_).Replace("`r`n", "`n") }) -join "`n"
$made = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($text))).ToLower()
if ($Which) { return $made }
$source = 'https://projects.blender.org/blender/blender.git'
$commit = '70aa7e1f8e6e0f07d4c726b0d8e85066a56b00bc'
$libraries = 'https://projects.blender.org/blender/lib-windows_x64.git'
$of = '877c39f494ea17402a1d9ce8cc078bddb754cc74'
$nvidia = 'https://developer.download.nvidia.com/compute/cuda/redist'      # of CUDA 12.9.1, the version that Blender makes the part for all cards with
$tools = @{ 'cuda_nvcc/windows-x86_64/cuda_nvcc-windows-x86_64-12.9.86-archive.zip'     = '227b109663b5e57d2718bcabb24a4ba0d9d4e52d958e327dc476f7c28691be85'
            'cuda_cudart/windows-x86_64/cuda_cudart-windows-x86_64-12.9.79-archive.zip' = '179e9c43b0735ffe67207b3da556eb5a0c50f3047961882b7657d3b822d34ef8' }
$cards = 'compute_75'                                        # GeForce GTX 16, RTX 20 and newer: the driver makes the part for the card itself from it, once
if (Test-Path $Out) { throw "$Out is already there. Move it away to make it again." }
$work = Join-Path ([IO.Path]::GetTempPath()) ('c' + [guid]::NewGuid().ToString('N').Substring(0, 6))      # short, because Windows does not like long paths
New-Item -ItemType Directory $work | Out-Null

function Take-Only($folder, $address, $version) {            # one version of a repository, without its history and with no files yet
    git init --quiet $folder
    git -C $folder config core.autocrlf false
    git -C $folder config core.longpaths true
    git -C $folder remote add origin $address
    git -C $folder config remote.origin.promisor true
    git -C $folder config remote.origin.partialclonefilter blob:none
    git -C $folder fetch --quiet --depth 1 --filter=blob:none origin $version
}
function Get-Big($text, $name, $to) {                       # the big file that a small one names, checked
    if ($text -notmatch 'oid sha256:([0-9a-f]{64})\s+size (\d+)') { throw "$($name) is not understood" }
    $sum, $size = $Matches[1], [long]$Matches[2]
    $ask = @{ operation = 'download'; transfers = @('basic'); objects = @(@{ oid = $sum; size = $size }) } | ConvertTo-Json -Depth 5
    foreach ($try in 1..5) {
        try {
            $answer = Invoke-RestMethod "$libraries/info/lfs/objects/batch" -Method Post -Body $ask -ContentType 'application/vnd.git-lfs+json' -Headers @{ Accept = 'application/vnd.git-lfs+json' }
            $get = $answer.objects[0].actions.download
            $headers = @{}
            if ($get.header) { $get.header.PSObject.Properties | ForEach-Object { $headers[$_.Name] = $_.Value } }
            Invoke-WebRequest $get.href -Headers $headers -OutFile "$work\file"
            if ((Get-FileHash "$work\file" -Algorithm SHA256).Hash -eq $sum) { Copy-Item "$work\file" $to -Force; $script:left += $size; return }
        } catch { Write-Host "  $($name): $($_.Exception.Message)" }
        Start-Sleep ($try * 10)
    }
    throw "$name could not be downloaded"
}
$left = 0
$env:GIT_LFS_SKIP_SMUDGE = '1'                               # the big files one after the other: the server refuses many at once

Write-Host 'Sources'
$src = "$work\source"
Take-Only $src $source $commit
git -C $src sparse-checkout set --no-cone /CMakeLists.txt /build_files/ /intern/cycles/ /intern/sky/ /intern/mikktspace/ /extern/cuew/ /release/license/ /COPYING /source/blender/blenkernel/BKE_blender_version.h
git -C $src checkout --quiet $commit
$patch = "$work\cycles.patch"
[IO.File]::WriteAllText($patch, [IO.File]::ReadAllText("$here\cycles.patch").Replace("`r`n", "`n"))
git -C $src apply $patch
Copy-Item "$here\sky_nishita.h" "$src\intern\sky\include\sky_nishita.h"
Copy-Item "$here\light.h" "$src\intern\cycles\app\light.h"

Write-Host 'Libraries'
$libs = "$work\libs"
Take-Only $libs $libraries $of
git -C $libs sparse-checkout set brotli eigen embree epoxy fmt freetype imath jpeg opencolorio openexr OpenImageIO openimagedenoise openjpeg openjph opensubdiv png pthreads pugixml tbb thorvg webp zlib zstd
git -C $libs checkout --quiet $of
$env:GIT_LFS_SKIP_SMUDGE = $null
Push-Location $libs
foreach ($file in Get-ChildItem -Recurse -File | Where-Object { $_.Length -lt 200 -and $_.FullName -notmatch '\\\.git\\' }) {
    $text = [IO.File]::ReadAllText($file.FullName)
    if (-not $text.StartsWith('version https://git-lfs')) { continue }      # it names a big file and is not it yet
    if ($file.Name -match '(_d|_debug|_d_\d_\d)\.(lib|dll)$' -or $file.Extension -eq '.pdb' -or $file.Name -match '_device_(sycl|cuda|hip)') { continue }      # for finding faults, or for graphics cards
    Get-Big $text $file.Name $file.FullName
}
Pop-Location
Write-Host ('  {0:N0} MB' -f ($left / 1MB))

Write-Host 'Compiler of NVIDIA'
$cuda = "$work\cuda"
New-Item -ItemType Directory $cuda | Out-Null
foreach ($name in $tools.Keys) {
    Invoke-WebRequest "$nvidia/$name" -OutFile "$work\tool.zip" -MaximumRetryCount 5 -RetryIntervalSec 15
    if ((Get-FileHash "$work\tool.zip" -Algorithm SHA256).Hash -ne $tools[$name]) { throw "$name is not the file it was" }
    Expand-Archive "$work\tool.zip" "$work\tool" -Force
    foreach ($folder in Get-ChildItem "$work\tool" -Directory) { Copy-Item "$($folder.FullName)\*" $cuda -Recurse -Force }
}
if (-not (Test-Path "$cuda\lib\x64\cudart.lib")) {          # where CMake looks for it
    New-Item -ItemType Directory -Force "$cuda\lib\x64" | Out-Null
    Get-ChildItem $cuda -Recurse -Filter cudart.lib | Select-Object -First 1 | Copy-Item -Destination "$cuda\lib\x64"
}
# The set-up of Blender asks for these two also when Blender itself is not made. Nothing in Cycles uses them.
New-Item -ItemType Directory -Force "$libs\python\313", "$src\release\windows\manifest" | Out-Null
Set-Content "$src\release\windows\manifest\blender.exe.manifest.in" '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"/>'

Write-Host 'Program'
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -version '[17,' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'Install Visual Studio 2022 or newer with C++' }
cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" -vcvars_ver=14.44 >nul && set" | ForEach-Object { if ($_ -match '^([^=]+)=(.*)$') { Set-Item "env:$($Matches[1])" $Matches[2] } }
if ("$env:VCToolsVersion" -notlike '14.44*') { throw 'Add the C++ tools 14.44 to Visual Studio. The libraries were made with those.' }
$off = 'CYCLES_STANDALONE_GUI', 'CYCLES_OSL', 'CYCLES_PATH_GUIDING', 'CYCLES_HYDRA_RENDER_DELEGATE', 'CYCLES_DEVICE_OPTIX', 'CYCLES_DEVICE_HIP', 'CYCLES_DEVICE_HIPRT', 'CYCLES_DEVICE_ONEAPI', 'HIP_DYNLOAD',
    'OPENVDB', 'NANOVDB', 'USD', 'MATERIALX', 'PYTHON', 'ALEMBIC', 'JOLT', 'AUDASPACE', 'BLENDER_THUMBNAILER', 'CODEC_FFMPEG', 'CODEC_SNDFILE', 'WASAPI', 'DRACO', 'FFTW3', 'GMP', 'HARFBUZZ', 'FRIBIDI', 'HARU', 'INPUT_NDOF', 'INPUT_IME',
    'KTX', 'LIBMV', 'MANIFOLD', 'MESHOPTIMIZER', 'OPENAL', 'OPENTIMELINEIO', 'POTRACE', 'RUBBERBAND', 'XR_OPENXR', 'VULKAN_BACKEND', 'WINDOWS_BUNDLE_CRT', 'TBB_MALLOC_PROXY' | ForEach-Object { "-DWITH_$_=OFF" }
$on = '-DWITH_CYCLES_DEVICE_CUDA=ON', '-DWITH_CUDA_DYNLOAD=ON', '-DWITH_CYCLES_CUDA_BINARIES=ON', "-DCYCLES_CUDA_BINARIES_ARCH=$cards", "-DCUDA_TOOLKIT_ROOT_DIR=$($cuda.Replace('\', '/'))"
$env:Path = "$libs\pthreads\lib;$env:Path"                  # for the small program that packs the part for the cards
$PSNativeCommandUseErrorActionPreference = $false
cmake -G Ninja -C "$src\build_files\cmake\config\cycles_standalone.cmake" -S $src -B "$work\build" "-DLIBDIR=$($libs.Replace('\', '/'))" -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl "-DCMAKE_INSTALL_PREFIX=$work\made" @off @on *> "$work\build.log"
if (-not $LASTEXITCODE) { cmake --build "$work\build" --target cycles -- -k 0 *>> "$work\build.log" }
if ($LASTEXITCODE) { Get-Content "$work\build.log" | Select-String 'CMake Error|error C\d|error LNK|fatal error|^FAILED|unresolved' -NoEmphasis | ForEach-Object Line | Sort-Object -Unique | Select-Object -First 60; Get-Content "$work\build.log" -Tail 15; throw "The whole log is $work\build.log" }

Write-Host 'No file of Blender itself'
$at = "$work\build"
$used = @(ninja -C $at -t deps) + @(ninja -C $at -t inputs cycles) | ForEach-Object { $_.Trim().Trim('"') } | Where-Object { $_ -match '\.(c|cc|cpp|cxx|cu|h|hh|hpp|inl)$' } |      # the headers, then the files themselves
    ForEach-Object { [IO.Path]::GetFullPath($_, $at) } | Where-Object { $_ -like "$src\*" } | Sort-Object -Unique
$PSNativeCommandUseErrorActionPreference = $true
$files = @($used | Where-Object { $_ -match '\.(c|cc|cpp|cxx)$' }).Count
Write-Host "  $($used.Count) files were used, $files of them to compile"
if ($used.Count -lt 400 -or $files -lt 100) { throw 'That is too few to trust the list.' }
$gpl = $used | Where-Object { Select-String -LiteralPath $_ -Pattern 'SPDX-License-Identifier:.*GPL' -Quiet }
if ($gpl) { throw "These have the GPL licence:`n$($gpl -join "`n")" }

Write-Host 'Everything into one folder'
New-Item -ItemType Directory $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$program = Get-ChildItem "$work\build" -Recurse -Filter cycles.exe | Select-Object -First 1
Copy-Item $program.FullName $Out
$parts = @(Get-ChildItem "$work\build\intern" -Recurse -Filter 'kernel_*.zst')
if ($parts.Count -ne @($cards).Count) { Get-Content "$work\build.log" | Select-String 'cuda' -NoEmphasis | Select-Object -Last 20 | ForEach-Object Line; throw 'The part for NVIDIA cards is missing.' }
New-Item -ItemType Directory "$Out\lib" | Out-Null
$parts | Copy-Item -Destination "$Out\lib"                   # Cycles looks for it there
$dlls = @{}
Get-ChildItem $libs -Recurse -Filter *.dll | Where-Object { $_.Length -gt 1000 } | ForEach-Object { $dlls[$_.Name] = $_.FullName }
Get-ChildItem "$vs\VC\Redist\MSVC\14.*\x64\Microsoft.VC*.CRT" -Recurse -Filter *.dll | Sort-Object { [version]$_.VersionInfo.FileVersionRaw } | ForEach-Object { $dlls[$_.Name] = $_.FullName }      # the C++ parts of Windows that not every PC has
$others = @{}
git -C $libs ls-tree -r --name-only $of | Where-Object { $_ -match '\.dll$' } | ForEach-Object { $others[($_ -split '/')[-1]] = $_ }
$env:GIT_LFS_SKIP_SMUDGE = '1'
function Take($file) {                                       # the libraries a program asks for, and those that these ask for
    foreach ($line in dumpbin /nologo /dependents $file) {
        $name = $line.Trim()
        if ($name -notmatch '^[^\s:\\]+\.dll$' -or (Test-Path "$Out\$name")) { continue }
        if ($dlls.ContainsKey($name)) { Copy-Item $dlls[$name] $Out }
        elseif ($name -match '^(api|ext)-ms-' -or (Test-Path "$env:SystemRoot\System32\$name")) { continue }
        elseif ($others.ContainsKey($name)) {
            Write-Host "  $name, for $(Split-Path $file -Leaf)"
            Get-Big ((git -C $libs show "${of}:$($others[$name])") -join "`n") $name "$Out\$name"
        }
        else { throw "$name is missing, for $(Split-Path $file -Leaf)" }
        Take "$Out\$name"
    }
}
Take "$Out\cycles.exe"
foreach ($name in 'OpenImageDenoise_core.dll', 'OpenImageDenoise_device_cpu.dll') { if (-not (Test-Path "$Out\$name")) { Copy-Item $dlls[$name] $Out; Take "$Out\$name" } }
$licence = [IO.File]::ReadAllText("$src\release\license\license.md") -split '(?m)^(?=## )' | Where-Object { ($_ -split "`n")[0] -match 'Apache|BSD 2|BSD 3|bzip2|Freetype|libpng|libtiff|\[MIT\]|Zlib|Tomorrow|TOST|OpenSubdiv' }
$head = "# Cycles and its libraries`n`nThis folder has Cycles, the renderer of Blender, copyright 2011-2026 Blender Foundation, with the Apache 2.0 licence. DraftTour changed it: see mac/cycles/ in its repository. Nothing here is under the GPL.`nMade from $source at $commit. Of the libraries named below it has those that a picture needs. The files of Microsoft's C++ runtime have the licence of Visual Studio. lib/ has the drawing part of Cycles for NVIDIA cards, compiled with NVIDIA CUDA 12.9.`n`n"
[IO.File]::WriteAllText("$Out\LICENSES.md", $head + ($licence -join ''))
$listed = & "$Out\cycles.exe" --list-devices
if ("$listed" -notmatch 'CPU') { throw 'The program does not start.' }
Set-Content "$Out\made-from" $made
$listed
Get-ChildItem $Out -Recurse -File | ForEach-Object { '{0,8:N1} MB  {1}' -f ($_.Length / 1MB), $_.Name }
