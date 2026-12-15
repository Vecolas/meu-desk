; Leva o Tailscale oficial junto. So instala se a maquina ainda nao tiver, para
; nunca mexer numa instalacao (e num login) que ja existe.
!macro customInstall
  ${If} ${FileExists} "$PROGRAMFILES64\Tailscale\tailscale.exe"
    DetailPrint "Tailscale já instalado."
  ${Else}
    InitPluginsDir
    File "/oname=$PLUGINSDIR\tailscale.msi" "${BUILD_RESOURCES_DIR}\tailscale.msi"
    DetailPrint "Instalando o Tailscale..."
    ExecWait '"$SYSDIR\msiexec.exe" /i "$PLUGINSDIR\tailscale.msi" /passive /norestart' $0
    ; 3010 = instalado, falta reiniciar
    ${If} $0 != 0
    ${AndIf} $0 != 3010
      MessageBox MB_OK|MB_ICONEXCLAMATION "O Tailscale não foi instalado (código $0). Instale por tailscale.com/download e abra o Meu Desk." /SD IDOK
    ${EndIf}
  ${EndIf}
!macroend
