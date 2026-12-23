# Problema: Bloqueo de puertos USB por directivas locales de Windows

## **Solución:** renombrar o eliminar el archivo defectuoso:

```text
C:\Windows\System32\GroupPolicy\Machine\Registry.pol
```

Posteriormente, ejecutar:

```cmd
gpupdate /force
```
Windows pudo volver a procesar las directivas locales, se liberó la restricción USB y los dispositivos pudieron conectarse normalmente.

---

## TL;DR (Resumen)

Una PC que anteriormente pertenecía al dominio corporativo seguía bloqueando dispositivos USB, incluso después de haber sido retirada del dominio, cambiado su nombre y autorizado el uso de USB mediante las políticas del administrador de red.

**Causa raíz:** el archivo de directivas locales `Registry.pol` de la configuración de equipo estaba dañado. Su contenido comenzaba con bytes nulos (`00 00 00 00`) en lugar de la cabecera válida `PReg`.

Esto provocaba el error 1096 de Group Policy, impedía abrir `gpedit.msc` y evitaba que Windows procesara correctamente las directivas locales.

---

## 1. Descripción del problema

Equipo perteneciente anteriormente al dominio corporativo.

El dominio tenía configurada una política de seguridad que bloqueaba los puertos USB para impedir la conexión de dispositivos no autorizados.

Para permitir el uso de nuevos dispositivos se realizaron las siguientes acciones:

1. El administrador de red autorizó el uso de dispositivos USB mediante la política correspondiente.
2. Se intentó actualizar las directivas del equipo.
3. Se retiró el equipo del dominio.
4. Se comprobó que continuaba bloqueando los dispositivos USB.
5. Se cambió el nombre del equipo.
6. El problema persistió.

El equipo seguía comportándose como si tuviera activa la restricción USB, incluso estando fuera del dominio.

## 2. Pruebas y diagnósticos realizados

### 2.1. Actualización de directivas

Se ejecutó:

```cmd
gpupdate /force
```

Resultado: error al procesar la directiva de grupo.

Windows no podía aplicar la configuración de directiva basada en el Registro para el objeto `LocalGPO`.

### 2.2. Comprobación de restricciones de almacenamiento extraíble

Se ejecutó:

```cmd
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices" /s
```

Resultado: la clave no existía.

No se encontraron restricciones configuradas en esa ubicación.

### 2.3. Comprobación del servicio USBSTOR

Se ejecutó:

```cmd
reg query "HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR" /v Start
```

Resultado:

```text
Start    REG_DWORD    0x3
```

El servicio no estaba deshabilitado.

### 2.4. Comprobación de restricciones de instalación de dispositivos

Se ejecutó:

```cmd
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\DeviceInstall\Restrictions" /s
```

Se encontró:

```text
DenyRemovableDevices    REG_DWORD    0x1
```

Se modificó temporalmente a `0`, pero al reiniciar volvía a establecerse en `1`.

Esto indicaba que alguna configuración seguía imponiendo la restricción.

### 2.5. Generación del informe GPResult

Se ejecutó:

```cmd
gpresult /h "%USERPROFILE%\Desktop\gpresult.html"
```

El informe mostró:

- GPO aplicada: `Directiva de grupo local [LocalGPO]`.
- Ubicación de vínculo: Local.
- Extensión configurada: Registro.
- No se encontraron GPO de dominio aplicadas.

Esto confirmó que Windows seguía procesando directivas locales.

### 2.6. Error al abrir el Editor de directivas

Se intentó ejecutar:

```cmd
gpedit.msc
```

Resultado:

> No se puede abrir el objeto de directiva de grupo en este equipo. Puede que no tengas los permisos apropiados. Detalle: Error no especificado.

El problema persistía incluso utilizando una cuenta administradora local.

### 2.7. Identificación del evento 1096

Se consultó el registro de eventos mediante PowerShell:

```powershell
$e = Get-WinEvent -FilterHashtable @{
    LogName = 'System'
    ProviderName = 'Microsoft-Windows-GroupPolicy'
    Id = 1096
} -MaxEvents 1

$e.ToXml()
```

El evento reveló los siguientes datos:

| Campo | Resultado |
|---|---|
| Event ID | 1096 |
| ErrorCode | 13 |
| ErrorDescription | Datos no válidos |
| GPO | LocalGPO |
| FilePath | `C:\Windows\System32\GroupPolicy\Machine\registry.pol` |

**Este resultado permitió identificar directamente el archivo responsable del problema.**

### 2.8. Inspección hexadecimal de los archivos Registry.pol

Se ejecutó:

```powershell
Get-ChildItem "C:\Windows\System32\GroupPolicy" -Filter registry.pol -Recurse |
ForEach-Object {
    Write-Host "`n$($_.FullName)"
    Format-Hex -Path $_.FullName | Select-Object -First 2
}
```

Se encontró que el archivo:

```text
C:\Windows\System32\GroupPolicy\Machine\Registry.pol
```

comenzaba con:

```text
00 00 00 00 00 00 00 00
00 00 00 00 00 00 00 00
```

Esto indicaba que su cabecera era inválida.

Un archivo Registry.pol válido debe comenzar con:

```text
50 52 65 67 01 00 00 00
```

Corresponde a la firma `PReg` y su versión de formato.

También se inspeccionaron los archivos almacenados en `DataStore` y el archivo de políticas de usuario. Estos presentaban la cabecera válida.

Por lo tanto, el problema estaba localizado en el archivo de directivas de equipo, no en los archivos de caché del antiguo dominio.

---

## 3. Solución aplicada

Se identificó como defectuoso el siguiente archivo:

```text
C:\Windows\System32\GroupPolicy\Machine\Registry.pol
```

Se renombró o eliminó el archivo corrupto.

Comando utilizado para renombrarlo:

```powershell
Rename-Item `
"C:\Windows\System32\GroupPolicy\Machine\Registry.pol" `
"Registry.pol.corrupto"
```

A continuación, se ejecutó:

```cmd
gpupdate /force
```

### Resultado

- `gpedit.msc` volvió a abrir correctamente.
- Windows pudo procesar nuevamente las directivas locales.
- Se liberó el bloqueo de los dispositivos USB.
- Fue posible conectar dispositivos USB normalmente.

**Problema resuelto.**

---

## 4. Procedimiento resumido para futuros casos

Cuando un equipo fuera del dominio continúa bloqueando dispositivos USB y presenta problemas con las directivas locales:

1. Ejecutar `gpupdate /force` y comprobar si aparece el error 1096.
2. Intentar abrir `gpedit.msc`.
3. Consultar el evento 1096 en el registro de eventos de Windows.
4. Identificar el archivo indicado en `FilePath`.
5. Inspeccionar su cabecera mediante `Format-Hex`.
6. Si se confirma que `Machine\Registry.pol` está dañado, respaldarlo y renombrarlo.
7. Ejecutar `gpupdate /force`.
8. Comprobar que `gpedit.msc` abre correctamente.
9. Verificar nuevamente el funcionamiento de los dispositivos USB.

### Comandos principales de diagnóstico

```powershell
# Consultar evento 1096
Get-WinEvent -FilterHashtable @{
    LogName = 'System'
    ProviderName = 'Microsoft-Windows-GroupPolicy'
    Id = 1096
} -MaxEvents 3 | Format-List TimeCreated, Id, Message

# Inspeccionar archivos Registry.pol
Get-ChildItem "C:\Windows\System32\GroupPolicy" -Filter registry.pol -Recurse |
ForEach-Object {
    Write-Host "`n$($_.FullName)"
    Format-Hex -Path $_.FullName | Select-Object -First 2
}
```

---

## 5. Observaciones importantes

- Retirar un equipo del dominio no elimina necesariamente las directivas locales que ya están almacenadas.
- Cambiar el nombre del equipo tampoco elimina las restricciones locales.
- Un valor de Registro que vuelve a establecerse después de reiniciar puede estar siendo impuesto por una directiva u otro mecanismo de administración.
- El error 1096 con código 13 (`Datos no válidos`) puede indicar corrupción o contenido inválido en el archivo de políticas.
- No se debe eliminar indiscriminadamente toda la carpeta `C:\Windows\System32\GroupPolicy`.
- No se deben eliminar los archivos de `GroupPolicy\DataStore` como parte de esta reparación.
- Antes de renombrar un archivo de políticas, es recomendable conservar una copia de seguridad.

**Conclusión:** el bloqueo USB no se debía a que el equipo continuara perteneciendo al dominio, sino a que la configuración local de Windows tenía un archivo `Registry.pol` de equipo corrupto que impedía procesar correctamente las directivas.