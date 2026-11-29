; Bộ cài TMP Studio Colab (Inno Setup 6). Được biên dịch bởi `tmp-studio-colab-cli.cmd release`:
;   ISCC.exe /Q /DAppVersion=<phiên bản> /DStageDir=<thư mục đã dàn sẵn> /DOutputDir=dist /DOutputBase=TMP-Studio-Colab-Setup-<phiên bản> installer/TMP-Studio-Colab.iss
; Thư mục đã dàn sẵn chứa đúng nội dung bản phát hành (xem tmp_studio/release.py: stage):
;   Cai dat TMP Studio Colab.cmd, TMP-Studio-Colab.cmd, tmp-studio-colab-cli.cmd, setup.ps1, requirements.txt,
;   config.example.yaml, README.md, tmp_studio/, runtime/python (nếu kèm Python).
; File này MỚI VIẾT LẠI cho TMP Studio Colab 0.4.0 — chưa từng có trong repo trước đây, CHƯA ĐƯỢC KIỂM CHỨNG
; bằng một lần chạy release thật. Lần đầu chạy `release` trên máy Windows phải xem kỹ log của Inno Setup.
#ifndef AppVersion
  #define AppVersion "0.5.0"
#endif
#ifndef StageDir
  #define StageDir "."
#endif
#ifndef OutputDir
  #define OutputDir "dist"
#endif
#ifndef OutputBase
  #define OutputBase "TMP-Studio-Colab-Setup"
#endif

[Setup]
AppId={{971B6338-147A-460A-B69B-49291D3E9CA3}
AppName=TMP Studio Colab
AppVersion={#AppVersion}
AppPublisher=TMP Studio Colab
AppPublisherURL=https://github.com/thienhash-coder/TMP-Studio-Colab
DefaultDirName={userdocs}\TMP-Studio-Colab
; KHONG cai vao Program Files: setup.ps1 buoc 1 tu choi thu muc Program Files vi app can tu ghi file (workspace/output/config) vao thu muc cai dat.
DefaultGroupName=TMP Studio Colab
DisableProgramGroupPage=yes
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBase}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\tmp_studio\web\static\icon.ico
SetupIconFile={#StageDir}\tmp_studio\web\static\icon.ico

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
; Toàn bộ thư mục đã dàn sẵn vào thư mục cài. Không chép workspace/output/config.yaml/keys.json:
; chúng là dữ liệu của máy người dùng, không nằm trong thư mục dàn sẵn (xem release.py: collect).
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\TMP Studio Colab"; Filename: "{app}\TMP-Studio-Colab.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\tmp_studio\web\static\icon.ico"
Name: "{group}\TMP Studio Colab"; Filename: "{app}\TMP-Studio-Colab.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\tmp_studio\web\static\icon.ico"
Name: "{group}\Gỡ cài đặt TMP Studio Colab"; Filename: "{uninstallexe}"

[Run]
; Chạy màn hình chờ cài đặt (installer/Setup-UI.ps1): cửa sổ đen-vàng hiện bước,
; nhật ký và thanh tiến độ; setup.ps1 chạy ẩn ở dưới (tạo .venv, tải thư viện ~3 GB,
; ffmpeg, tạo biểu tượng rồi mở TMP Studio Colab). Chạy nền (nowait) để trình cài không treo.
; Người dùng có thể bỏ tick để tự bấm đúp "Cai dat TMP Studio Colab.cmd" sau.
Filename: "{cmd}"; Parameters: "/c powershell -WindowStyle Hidden -NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\Setup-UI.ps1"""; Description: "Cài đặt TMP Studio Colab ngay (cần mạng, mất vài phút)"; Flags: postinstall nowait skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Keep: Integer;
begin
  { Hỏi trước khi gỡ: giữ video, cấu hình và key kích hoạt, hay xóa hết. Mặc định là GIỮ. }
  if CurUninstallStep = usUninstall then
  begin
    Keep := MsgBox('Giữ lại video, cấu hình và key kích hoạt của bạn không?' + #13#10 +
      'Chọn Có để giữ lại thư mục workspace, output và file config.yaml.' + #13#10 +
      'Chọn Không để xóa hết dữ liệu của TMP Studio Colab trên máy này.',
      mbConfirmation, MB_YESNO);
    if Keep = IDNO then
    begin
      DelTree(ExpandConstant('{app}\workspace'), True, True, True);
      DelTree(ExpandConstant('{app}\output'), True, True, True);
      DeleteFile(ExpandConstant('{app}\config.yaml'));
      DeleteFile(ExpandConstant('{app}\config.yaml.bak'));
      DeleteFile(ExpandConstant('{app}\keys.json'));
    end;
  end;
end;
