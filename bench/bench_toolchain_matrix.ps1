<#
  四工具链五维对照量具（2026-12-30）
  同一批 bench/*.c 与 bench/eq/*.{rs,go} 的等价实现，量：
    编译速度 / 运行速度 / 编译器体积 / 产物体积 / 内存
  内存用 Windows 作业对象内核计数（整棵进程树，含 cc1/ld/go 子进程），口径 = 提交内存峰值。

  用法： powershell -NoProfile -ExecutionPolicy Bypass -File bench\bench_toolchain_matrix.ps1
  需要： gcc、rustc、go 在 PATH 或下列 $CC 里；甲言用仓库根 qcc_zh_seed.exe
  输出： bench\toolchain_matrix.json
#>
$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
$root = Split-Path -Parent $here
$out  = Join-Path $here 'tm_out'
New-Item -ItemType Directory -Force -Path $out | Out-Null

Add-Type -TypeDefinition (Get-Content -Raw (Join-Path $here 'JobMem.cs')) -Language CSharp -ErrorAction Stop

$CC = @{
  jiayan = (Join-Path $root 'qcc_zh_seed.exe')
  gcc    = 'gcc'
  rustc  = 'rustc'
  go     = 'go'
}

$benches = @('hello', 'loopsum', 'frames', 'ptrchain', 'calls')
$tools   = @('jiayan', 'gcc', 'rustc', 'go')
$rows    = @()

foreach ($b in $benches) {
  foreach ($t in $tools) {
    $exe = Join-Path $out ("{0}_{1}.exe" -f $b, $t)
    switch ($t) {
      'jiayan' { $argLine = ('"{0}" -o "{1}" -O2' -f (Join-Path $here "$b.c"), $exe) }
      'gcc'    { $argLine = ('-O2 -o "{0}" "{1}"' -f $exe, (Join-Path $here "$b.c")) }
      'rustc'  { $argLine = ('-O -o "{0}" "{1}"' -f $exe, (Join-Path $here "eq\$b.rs")) }
      'go'     { $argLine = ('build -o "{0}" "{1}"' -f $exe, (Join-Path $here "eq\$b.go")) }
    }
    [void][JobMem]::Measure($CC[$t], $argLine, $here)     # 预热
    $bestMs = [double]::MaxValue; $peakJob = 0.0; $crc = 0
    for ($k = 0; $k -lt 3; $k++) {
      $r = [JobMem]::Measure($CC[$t], $argLine, $here)
      if ($r[0] -lt $bestMs) { $bestMs = $r[0] }
      if ($r[1] -gt $peakJob) { $peakJob = $r[1] }
      $crc = [int]$r[3]
    }
    $size = 0
    if (Test-Path $exe) { $size = (Get-Item $exe).Length }
    $runMs = 0.0; $runJob = 0.0; $rrc = -999; $rout = ''
    if ($size -gt 0) {
      [void][JobMem]::Measure($exe, '', $here)
      $b2 = [double]::MaxValue
      for ($k = 0; $k -lt 3; $k++) {
        $r = [JobMem]::Measure($exe, '', $here)
        if ($r[0] -lt $b2) { $b2 = $r[0] }
        if ($r[1] -gt $runJob) { $runJob = $r[1] }
        $rrc = [int]$r[3]
        $rout = [JobMem]::LastOutput
      }
      $runMs = $b2
    }
    $rows += [pscustomobject]@{
      bench = $b; tool = $t
      compile_ms = [math]::Round($bestMs,1); compile_peak_MB = [math]::Round($peakJob,1); compile_rc = $crc
      exe_bytes = $size
      run_ms = [math]::Round($runMs,2); run_peak_MB = [math]::Round($runJob,1); run_rc = $rrc
      stdout = $rout
    }
    Write-Host ("[{0,-8} {1,-6}] compile {2,7} ms peak {3,6} MB exe {4,9} B run {5,8} ms rpeak {6,6} MB rc={7} out={8}" -f `
      $b,$t,$bestMs,$peakJob,$size,$runMs,$runJob,$rrc,$rout)
  }
}
$rows | ConvertTo-Json -Depth 5 | Out-File -Encoding UTF8 (Join-Path $here 'toolchain_matrix.json')
Write-Host '=== 完成 → bench\toolchain_matrix.json ==='