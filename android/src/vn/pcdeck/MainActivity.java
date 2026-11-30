package vn.pcdeck;

import android.app.Activity;
import android.app.ActivityOptions;
import android.content.ComponentName;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.Manifest;
import android.content.pm.PackageManager;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;

/** Màn hình toàn phần: giao diện nằm sẵn trong app (assets), chỉ gửi lệnh sang PC. */
public class MainActivity extends Activity {
    private WebView web;
    private SpeechRecognizer sr;
    private boolean wantListen;

    /** Gửi sự kiện sang JS: window.onSpeech({type, text}) */
    private void speechEvent(String type, String text) {
        String js = "window.onSpeech&&onSpeech(" + JSONObject.quote(type) + "," + JSONObject.quote(text == null ? "" : text) + ")";
        runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    private void startListen() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            wantListen = true;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 7);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { speechEvent("error", "Tablet không có dịch vụ nhận giọng nói"); return; }
        if (sr == null) {
            sr = SpeechRecognizer.createSpeechRecognizer(this);
            sr.setRecognitionListener(new RecognitionListener() {
                public void onReadyForSpeech(Bundle p) { speechEvent("ready", ""); }
                public void onBeginningOfSpeech() { }
                public void onRmsChanged(float v) { }
                public void onBufferReceived(byte[] b) { }
                public void onEndOfSpeech() { speechEvent("end", ""); }
                public void onError(int e) { speechEvent("error", String.valueOf(e)); }
                public void onResults(Bundle r) {
                    ArrayList<String> a = r.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    speechEvent("final", a != null && !a.isEmpty() ? a.get(0) : "");
                }
                public void onPartialResults(Bundle r) {
                    ArrayList<String> a = r.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    if (a != null && !a.isEmpty()) speechEvent("partial", a.get(0));
                }
                public void onEvent(int t, Bundle p) { }
            });
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "vi-VN");
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 2000L);
        sr.startListening(i);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        if (code == 7) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) { if (wantListen) startListen(); }
            else speechEvent("error", "Chưa cho phép dùng micro");
            wantListen = false;
        }
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this);
        web.setBackgroundColor(0xFF000000);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Bridge(), "Android");
        WebView.setWebContentsDebuggingEnabled(true);
        web.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                android.util.Log.i("PCDeck", m.message() + " @" + m.lineNumber());
                return true;
            }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
        NotifStore.setListener(() -> runOnUiThread(() ->
                web.evaluateJavascript("window.onNotifs&&window.onNotifs()", null)));
    }

    @Override
    protected void onResume() {
        super.onResume();
        hideBars();
        web.evaluateJavascript("window.onNotifs&&window.onNotifs()", null);
    }

    @Override
    public void onWindowFocusChanged(boolean f) {
        super.onWindowFocusChanged(f);
        if (f) hideBars();
    }

    @SuppressWarnings("deprecation")
    private void hideBars() {
        web.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
    }

    @Override
    protected void onDestroy() {
        if (sr != null) sr.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() { /* không thoát khi lỡ bấm Back */ }

    private boolean notifAccess() {
        String flat = Settings.Secure.getString(getContentResolver(), "enabled_notification_listeners");
        return flat != null && flat.contains(new ComponentName(this, NotifService.class).flattenToString());
    }

    class Bridge {
        @JavascriptInterface public String notifs() { return NotifStore.json(); }
        @JavascriptInterface public boolean hasNotifAccess() { return notifAccess(); }

        @JavascriptInterface public void openNotifSettings() {
            startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
        }

        @JavascriptInterface public void clearNotifs() { NotifStore.clear(); }

        @JavascriptInterface public void dismiss(String id) { NotifStore.take(id); }

        /** Mở đúng cuộc trò chuyện trong app chat. */
        @JavascriptInterface public void open(String id) {
            NotifStore.Item it = NotifStore.take(id);
            if (it == null) return;
            try {
                if (it.intent != null) {
                    if (Build.VERSION.SDK_INT >= 34) {
                        ActivityOptions o = ActivityOptions.makeBasic();
                        o.setPendingIntentBackgroundActivityStartMode(
                                ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
                        it.intent.send(MainActivity.this, 0, null, null, null, null, o.toBundle());
                    } else {
                        it.intent.send();
                    }
                    return;
                }
            } catch (Exception ignored) { }
            Intent i = getPackageManager().getLaunchIntentForPackage(it.pkg);
            if (i != null) startActivity(i);
        }

        @JavascriptInterface public void listen() { runOnUiThread(MainActivity.this::startListen); }

        @JavascriptInterface public void stopListen() { runOnUiThread(() -> { if (sr != null) sr.stopListening(); }); }

        @JavascriptInterface public void cancelListen() { runOnUiThread(() -> { if (sr != null) sr.cancel(); }); }

        /** Gọi HTTPS từ phía Java (tránh CORS của WebView). Kết quả: window.onHttp(id, status, body) */
        @JavascriptInterface public void http(final String id, final String url, final String key, final String body) {
            new Thread(() -> {
                int code = 0; String out;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(8000); c.setReadTimeout(25000);
                    c.setRequestMethod("POST"); c.setDoOutput(true);
                    c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                    if (key != null && !key.isEmpty()) c.setRequestProperty("x-goog-api-key", key);
                    try (OutputStream o = c.getOutputStream()) { o.write(body.getBytes("UTF-8")); }
                    code = c.getResponseCode();
                    InputStream in = code < 400 ? c.getInputStream() : c.getErrorStream();
                    ByteArrayOutputStream bo = new ByteArrayOutputStream();
                    byte[] buf = new byte[8192]; int n;
                    if (in != null) while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                    out = bo.toString("UTF-8");
                } catch (Exception e) { out = "{\"error\":{\"message\":" + JSONObject.quote(String.valueOf(e)) + "}}"; }
                final String js = "window.onHttp&&onHttp(" + JSONObject.quote(id) + "," + code + "," + JSONObject.quote(out) + ")";
                runOnUiThread(() -> web.evaluateJavascript(js, null));
            }).start();
        }

        @JavascriptInterface public void launch(String pkg) {
            Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
            if (i != null) startActivity(i);
        }
    }
}
