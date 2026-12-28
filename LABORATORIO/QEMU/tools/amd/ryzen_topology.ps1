# Solo inventario PCI presente, sin rutas de instancia ni numeros de serie.
$ErrorActionPreference = 'Stop'
$devices = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'PCI\*' })
$rows = foreach ($device in $devices) {
    $properties = @{}
    Get-PnpDeviceProperty -InstanceId $device.InstanceId | ForEach-Object {
        $properties[$_.KeyName] = $_.Data
    }
    $classes = @($properties.DEVPKEY_Device_CompatibleIds -match '^PCI\\CC_[0-9A-F]{6}$')
    if (!$classes.Count -or $device.InstanceId -notmatch '^PCI\\VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})') {
        throw 'Falta clase o modelo PCI'
    }
    $row = [ordered]@{
        model = $Matches[1] + ':' + $Matches[2]
        bus = $properties.DEVPKEY_Device_BusNumber
        address = $properties.DEVPKEY_Device_Address
        path = $properties.DEVPKEY_Device_LocationPaths[0]
        class = $classes[0].Substring(7)
    }
    if ($row.class -eq '0C0330') {
        $entity = Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPDeviceID -eq $device.InstanceId }
        $resources = Get-CimAssociatedInstance -InputObject $entity -Association Win32_PnPAllocatedResource
        $row.irq_count = @($resources | Where-Object { $_.CimClass.CimClassName -eq 'Win32_IRQResource' }).Count
        $row.support = $properties.DEVPKEY_PciDevice_InterruptSupport
        $row.maximum = $properties.DEVPKEY_PciDevice_InterruptMessageMaximum
    }
    [pscustomobject]$row
}
$rows | Sort-Object bus,address | ConvertTo-Json -Depth 4 -Compress
