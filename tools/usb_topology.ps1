# Solo datos de ubicacion de los controladores PCI. Sin seriales ni dispositivos HID.
$ErrorActionPreference='Stop'
@(Get-CimInstance Win32_USBController | ForEach-Object {
    $id=$_.PNPDeviceID
    if ($id -match '^PCI\\VEN_([A-F0-9]{4})&DEV_([A-F0-9]{4})') {
        $model=$Matches[1]+':'+$Matches[2]
        $bus=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_BusNumber).Data
        $address=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Address).Data
        $path=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_LocationPaths).Data
        [pscustomobject]@{model=$model; bus=$bus;address=$address;path=$path[0]}
    }
}) | Sort-Object bus,address | ConvertTo-Json -Compress
