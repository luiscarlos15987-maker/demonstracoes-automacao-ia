param([switch]$Advanced)
# Consultas locais; não altera configuração, serviços ou arquivos.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Read-Section([scriptblock]$Query) {
    try { @{ status = 'ok'; data = (& $Query) } }
    catch { @{ status = 'unknown'; data = $null } }
}
$result = [ordered]@{}
$result.hardware = Read-Section {
    $cpu = @(Get-CimInstance Win32_Processor)
    $os = Get-CimInstance Win32_OperatingSystem
    $gpu = @(Get-CimInstance Win32_VideoController)
    $load = @($cpu | Where-Object { $null -ne $_.LoadPercentage })
    @{ cpu = @($cpu | ForEach-Object { $_.Name.Trim() }); logical_cores = [int](($cpu | Measure-Object NumberOfLogicalProcessors -Sum).Sum);
       cpu_percent = if ($load.Count) { [math]::Round(($load | Measure-Object LoadPercentage -Average).Average,1) } else { $null };
       ram_total_gib = [math]::Round($os.TotalVisibleMemorySize / 1MB,2); ram_free_gib = [math]::Round($os.FreePhysicalMemory / 1MB,2);
       gpu = @($gpu | ForEach-Object { $_.Name }) }
}
$result.windows = Read-Section {
    $os = Get-CimInstance Win32_OperatingSystem
    @{ edition = $os.Caption; version = $os.Version; build = $os.BuildNumber; uptime_hours = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours,1) }
}
$result.storage = Read-Section {
    $disks = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3')
    @{ volumes = @($disks | ForEach-Object { @{ drive = $_.DeviceID; size_gib = if ($_.Size) {[math]::Round($_.Size / 1GB,2)} else {$null}; free_gib = if ($null -ne $_.FreeSpace) {[math]::Round($_.FreeSpace / 1GB,2)} else {$null}; free_percent = if ($_.Size -and $null -ne $_.FreeSpace) {[math]::Round(100 * $_.FreeSpace / $_.Size,1)} else {$null} } }) }
}
$result.network = Read-Section {
    @{ ip_enabled_adapters = @(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True').Count }
}
$result.services = Read-Section {
    $services = @('WinDefend','MpsSvc','wuauserv','vmcompute','WslService','LxssManager','com.docker.service')
    $states = [ordered]@{}
    foreach ($name in $services) { $s = Get-Service -Name $name -ErrorAction SilentlyContinue; $states[$name] = if ($s) { [string]$s.Status } else { 'not_found_or_unavailable' } }
    $states
}
$result.defender = Read-Section {
    $s = Get-MpComputerStatus
    @{ antivirus = $s.AntivirusEnabled; realtime = $s.RealTimeProtectionEnabled }
}
$result.firewall = Read-Section {
    @{ profiles = @(Get-NetFirewallProfile | ForEach-Object { @{ name = [string]$_.Name; enabled = [string]$_.Enabled } }) }
}
if ($Advanced) {
    $result.memory_inventory = Read-Section {
        $sticks = @(Get-CimInstance Win32_PhysicalMemory)
        $os = Get-CimInstance Win32_OperatingSystem
        if (!$sticks.Count -or @($sticks | Where-Object { !$_.Capacity }).Count) { throw 'Inventory unavailable' }
        @{ installed_gib = [math]::Round(($sticks | Measure-Object Capacity -Sum).Sum / 1GB,2);
           visible_gib = [math]::Round($os.TotalVisibleMemorySize / 1MB,2);
           modules = @($sticks | ForEach-Object { @{ capacity_gib = [math]::Round($_.Capacity / 1GB,2); configured_speed_reported = $_.ConfiguredClockSpeed } }) }
    }
    $result.physical_disks = Read-Section {
        $disks = @(Get-PhysicalDisk -ErrorAction Stop)
        if (!$disks.Count) { throw 'No inventory' }
        @{ disks = @($disks | ForEach-Object { @{ size_gib = [math]::Round($_.Size / 1GB,2); media_type = [string]$_.MediaType; health = [string]$_.HealthStatus; operational = @($_.OperationalStatus | ForEach-Object { [string]$_ }) } }) }
    }
    $result.processes = Read-Section {
        $procs = @(Get-Process -ErrorAction Stop)
        @{ total = $procs.Count; top_working_set = @($procs | Sort-Object WorkingSet64 -Descending | Select-Object -First 8 | ForEach-Object { @{ name = $_.ProcessName; working_set_mib = [math]::Round($_.WorkingSet64 / 1MB,1) } }) }
    }
    $result.system_events = Read-Section {
        $events = @()
        try { $events = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Level = @(1,2); StartTime = (Get-Date).AddHours(-24) } -MaxEvents 100 -ErrorAction Stop) }
        catch { if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw } }
        @{ window_hours = 24; sample_limit = 100; observed = $events.Count; critical = @($events | Where-Object { $_.Level -eq 1 }).Count; errors = @($events | Where-Object { $_.Level -eq 2 }).Count; sample_may_be_truncated = ($events.Count -ge 100) }
    }
    $result.virtualization = Read-Section {
        $cs = Get-CimInstance Win32_ComputerSystem
        $cpus = @(Get-CimInstance Win32_Processor)
        $features = @(Get-CimInstance Win32_OptionalFeature -Filter "Name='Microsoft-Windows-Subsystem-Linux' OR Name='VirtualMachinePlatform' OR Name='Microsoft-Hyper-V-All'")
        @{ hypervisor_present = $cs.HypervisorPresent;
           firmware_flags = @($cpus | ForEach-Object { $_.VirtualizationFirmwareEnabled });
           optional_features = @($features | ForEach-Object { @{ name = $_.Name; install_state = $_.InstallState } }) }
    }
}
$result | ConvertTo-Json -Depth 8 -Compress
