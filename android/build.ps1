# Build PC Deck APK không cần Gradle: aapt2 -> javac -> d8 -> zipalign -> apksigner
$ErrorActionPreference = "Stop"
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.21.102-hotspot"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
$BT  = "C:\Android\sdk\build-tools\34.0.0"
$JAR = "C:\Android\sdk\platforms\android-34\android.jar"
$D   = $PSScriptRoot
$O   = "$D\build"

Remove-Item -Recurse -Force $O -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$O\gen","$O\classes","$O\dex","$O\assets" | Out-Null
Copy-Item "$D\..\index.html" "$O\assets\index.html"

& "$BT\aapt2.exe" compile --dir "$D\res" -o "$O\res.zip"
if ($LASTEXITCODE) { throw "aapt2 compile" }
& "$BT\aapt2.exe" link -I $JAR --manifest "$D\AndroidManifest.xml" -A "$O\assets" --java "$O\gen" -o "$O\base.apk" "$O\res.zip"
if ($LASTEXITCODE) { throw "aapt2 link" }

$src = Get-ChildItem -Recurse "$D\src","$O\gen" -Filter *.java | ForEach-Object FullName
& javac -encoding UTF-8 -source 11 -target 11 -Xlint:-options -classpath $JAR -d "$O\classes" $src
if ($LASTEXITCODE) { throw "javac" }

$cls = Get-ChildItem -Recurse "$O\classes" -Filter *.class | ForEach-Object FullName
& "$BT\d8.bat" --release --min-api 26 --lib $JAR --output "$O\dex" $cls
if ($LASTEXITCODE) { throw "d8" }

Copy-Item "$O\base.apk" "$O\unsigned.apk"
Push-Location "$O\dex"; & jar uf "$O\unsigned.apk" classes.dex; Pop-Location
& "$BT\zipalign.exe" -f -p 4 "$O\unsigned.apk" "$O\aligned.apk"
if ($LASTEXITCODE) { throw "zipalign" }

# Khoá ký và mật khẩu để riêng (không đưa lên git). Lần đầu build thì tự tạo cả hai.
$ks = "$D\pcdeck.keystore"
$pf = "$D\keystore_pass.txt"
if (-not (Test-Path $pf)) {
  if (Test-Path $ks) { throw "Thiếu $pf (mật khẩu của pcdeck.keystore)" }
  -join ((48..57 + 97..122) | Get-Random -Count 16 | ForEach-Object { [char]$_ }) | Set-Content -NoNewline $pf
}
$pw = (Get-Content $pf -Raw).Trim()
if (-not (Test-Path $ks)) {
  & keytool -genkeypair -keystore $ks -alias pcdeck -keyalg RSA -keysize 2048 -validity 10000 `
    -storepass $pw -keypass $pw -dname "CN=PC Deck" | Out-Null
}
& "$BT\apksigner.bat" sign --ks $ks --ks-pass "pass:$pw" --out "$D\..\PCDeck.apk" "$O\aligned.apk"
if ($LASTEXITCODE) { throw "apksigner" }
& "$BT\apksigner.bat" verify "$D\..\PCDeck.apk"
Get-Item "$D\..\PCDeck.apk" | Select-Object FullName, Length
