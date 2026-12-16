Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"

Name "LocalVoice Studio"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\LocalVoiceStudio"
InstallDirRegKey HKCU "Software\LocalVoiceStudio" "InstallDir"
ShowInstDetails show
ShowUninstDetails show

Var Portable
Var RuntimeError
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchStudio
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_RUN_TEXT "Apri LocalVoice Studio / Open LocalVoice Studio"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Italian"
!insertmacro MUI_LANGUAGE "English"

LangString CoreName ${LANG_ITALIAN} "Applicazione e collegamento nel menu Start"
LangString CoreName ${LANG_ENGLISH} "Application and Start menu shortcut"
LangString CoreDesc ${LANG_ITALIAN} "Frontend compilato, backend e istruzioni. Mantiene i progetti e i modelli esistenti."
LangString CoreDesc ${LANG_ENGLISH} "Built frontend, backend and documentation. Existing projects and models are kept."
LangString DownloadName ${LANG_ITALIAN} "Ambiente Python e CUDA"
LangString DownloadName ${LANG_ENGLISH} "Python and CUDA runtime"
LangString DownloadDesc ${LANG_ITALIAN} "Al primo avvio richiede Internet per scaricare diversi GB di librerie locali. I modelli si scelgono nell'app."
LangString DownloadDesc ${LANG_ENGLISH} "Initial setup downloads several GB of local libraries. Choose model downloads in the app."
LangString RuntimeFailed ${LANG_ITALIAN} "Impossibile completare l'ambiente. Esegui Install.cmd nella cartella di installazione e consulta il log."
LangString RuntimeFailed ${LANG_ENGLISH} "The runtime could not be prepared. Run Install.cmd in the installation folder and check the log."

Section "$(CoreName)" Core
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ${If} $Portable != 1
    SetShellVarContext current
    WriteRegStr HKCU "Software\LocalVoiceStudio" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio" "DisplayName" "LocalVoice Studio"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio" "NoModify" 1
    CreateDirectory "$SMPROGRAMS\LocalVoice Studio"
    CreateShortcut "$SMPROGRAMS\LocalVoice Studio\LocalVoice Studio.lnk" "$INSTDIR\Start.cmd"
    CreateShortcut "$SMPROGRAMS\LocalVoice Studio\Stop LocalVoice Studio.lnk" "$INSTDIR\Stop.cmd"
  ${Else}
    FileOpen $0 "$INSTDIR\.portable" w
    FileClose $0
  ${EndIf}
SectionEnd

Section "$(DownloadName)" Runtime
  IfFileExists "$INSTDIR\.runtime\studio.pid" runtime_error
  DetailPrint "Preparing Python, PyTorch and audio libraries..."
  ExecWait '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\scripts\Windows.ps1" Install -Packaged' $RuntimeError
  ${If} $RuntimeError != 0
    Goto runtime_error
  ${EndIf}
  Goto runtime_done
  runtime_error:
    SetErrorLevel 1
    IfSilent runtime_done
    MessageBox MB_ICONEXCLAMATION "$(RuntimeFailed)"
  runtime_done:
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${Core} "$(CoreDesc)"
  !insertmacro MUI_DESCRIPTION_TEXT ${Runtime} "$(DownloadDesc)"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "LocalVoice Studio richiede Windows x64."
    Abort
  ${EndIf}
  StrCpy $Portable 0
  StrCpy $RuntimeError 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/PORTABLE" $1
  ${IfNot} ${Errors}
    StrCpy $Portable 1
  ${EndIf}
  ClearErrors
  ${GetOptions} $0 "/NORUNTIME" $1
  ${IfNot} ${Errors}
    !insertmacro UnselectSection ${Runtime}
  ${EndIf}
FunctionEnd

Function LaunchStudio
  IfFileExists "$INSTDIR\.venv\Scripts\python.exe" +2 0
  Return
  ExecShell "open" "$INSTDIR\Start.cmd"
FunctionEnd

Section "Uninstall"
  IfFileExists "$INSTDIR\.runtime\studio.pid" 0 stopped
  ExecWait '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\scripts\Windows.ps1" Stop' $0
  ${If} $0 != 0
    SetErrorLevel 1
    Abort
  ${EndIf}
  stopped:
  IfFileExists "$INSTDIR\.portable" remove_files
  SetShellVarContext current
  Delete "$SMPROGRAMS\LocalVoice Studio\LocalVoice Studio.lnk"
  Delete "$SMPROGRAMS\LocalVoice Studio\Stop LocalVoice Studio.lnk"
  RMDir "$SMPROGRAMS\LocalVoice Studio"
  ReadRegStr $0 HKCU "Software\LocalVoiceStudio" "InstallDir"
  ${If} $0 == $INSTDIR
    DeleteRegKey HKCU "Software\LocalVoiceStudio"
    DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalVoiceStudio"
  ${EndIf}
  remove_files:
  !include "${REMOVE_LIST}"
  Delete "$INSTDIR\.portable"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
