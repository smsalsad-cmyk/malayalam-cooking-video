package com.videostudio.app;

import android.Manifest;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/**
 * UltraVideo: a small Android shell around the studio server.
 * First start: asks for the server address (your PC on Wi-Fi, or a cloud server).
 * Then it shows the app from that server and saves finished videos to the phone.
 */
public class MainActivity extends Activity {

    private static final String PREFS = "videostudio";
    private static final String KEY_SERVER = "server_url";
    private static final int BRAND = Color.parseColor("#8B5CF6");

    private static final int PICK_PHOTO = 2;

    private WebView webView;
    private String serverUrl;
    private ValueCallback<Uri[]> photoCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#0D1022"));
        getWindow().setNavigationBarColor(Color.parseColor("#0D1022"));
        serverUrl = prefs().getString(KEY_SERVER, null);
        if (serverUrl == null) {
            showSetup(null);
        } else {
            showChecking();   // quick check first, so a wrong address never means a long blank screen
        }
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    // ---- Screen 1: server address --------------------------------------------

    private void showSetup(String error) {
        stopWaiting();
        waitHandler.removeCallbacks(loadTimeout);
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(48), dp(24), dp(24));
        box.setBackgroundColor(Color.parseColor("#0D1022"));

        TextView title = new TextView(this);
        title.setText("UltraVideo");
        title.setTextSize(24);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(Color.parseColor("#EEF0FB"));
        box.addView(title);

        TextView help = new TextView(this);
        help.setText("Type your server address.\n\n"
                + "Server on your PC (same Wi-Fi): http://192.168.1.20:8000\n"
                + "Cloud server: https://your-app.onrender.com");
        help.setTextSize(15);
        help.setTextColor(Color.parseColor("#9BA2C4"));
        help.setPadding(0, dp(12), 0, dp(16));
        box.addView(help);

        if (error != null) {
            TextView err = new TextView(this);
            err.setText(error);
            err.setTextColor(Color.parseColor("#FF8A80"));
            err.setPadding(0, 0, 0, dp(12));
            box.addView(err);
        }

        EditText input = new EditText(this);
        input.setHint("http://192.168.1.20:8000");
        input.setSingleLine(true);
        input.setTextColor(Color.parseColor("#EEF0FB"));
        input.setHintTextColor(Color.parseColor("#6B7299"));
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setImeOptions(EditorInfo.IME_ACTION_GO);
        if (serverUrl != null) input.setText(serverUrl);
        box.addView(input, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)));

        Button connect = new Button(this);
        connect.setText("Connect");
        connect.setTextColor(Color.WHITE);
        connect.setBackgroundColor(BRAND);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        lp.topMargin = dp(16);
        box.addView(connect, lp);

        Runnable go = () -> {
            String url = normalize(input.getText().toString());
            if (url == null) {
                Toast.makeText(this, "Please type a valid address", Toast.LENGTH_SHORT).show();
                return;
            }
            connect.setEnabled(false);
            connect.setText("Checking " + url + " …");
            probe(url, up -> {
                serverUrl = url;
                prefs().edit().putString(KEY_SERVER, url).apply();
                if (up) showWeb();
                else showSetup("Could not reach " + url + " (tried for 4 seconds).\n\n" + TIPS);
            });
        };
        connect.setOnClickListener(v -> go.run());
        input.setOnEditorActionListener((v, actionId, event) -> {
            go.run();
            return true;
        });

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(box);
        setContentView(scroll);
    }

    static String normalize(String raw) {
        String url = raw == null ? "" : raw.trim();
        if (url.isEmpty()) return null;
        if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
        while (url.endsWith("/")) url = url.substring(0, url.length() - 1);
        return URLUtil.isValidUrl(url) ? url : null;
    }

    static final String TIPS = "Check:\n"
            + "• start-server.bat is running on the PC\n"
            + "• the phone and PC are on the same Wi-Fi\n"
            + "• use the 192.168… address the server window shows (not 172.…, that one is only for WSA on the PC)\n"
            + "• when Windows asks about the firewall, allow Private networks";

    /** Ask the server if it is on, with short timeouts. The answer comes back on the main thread. */
    private void probe(String url, java.util.function.Consumer<Boolean> done) {
        new Thread(() -> {
            boolean ok = false;
            try {
                java.net.HttpURLConnection c =
                        (java.net.HttpURLConnection) new java.net.URL(url + "/api/info").openConnection();
                c.setConnectTimeout(4000);
                c.setReadTimeout(4000);
                ok = c.getResponseCode() == 200;
                c.disconnect();
            } catch (Exception ignored) {
            }
            final boolean up = ok;
            runOnUiThread(() -> done.accept(up));
        }).start();
    }

    private void showChecking() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(48), dp(24), dp(24));
        box.setBackgroundColor(Color.parseColor("#0D1022"));
        TextView title = new TextView(this);
        title.setText("UltraVideo");
        title.setTextSize(24);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(Color.parseColor("#EEF0FB"));
        box.addView(title);
        TextView msg = new TextView(this);
        msg.setText("Connecting to " + serverUrl + " …");
        msg.setTextSize(15);
        msg.setTextColor(Color.parseColor("#9BA2C4"));
        msg.setPadding(0, dp(12), 0, dp(16));
        box.addView(msg);
        Button change = new Button(this);
        change.setText("Change address");
        change.setTextColor(Color.parseColor("#EEF0FB"));
        change.setBackgroundColor(Color.parseColor("#212646"));
        box.addView(change, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52)));
        final boolean[] left = {false};
        change.setOnClickListener(v -> { left[0] = true; showSetup(null); });
        setContentView(box);
        final String url = serverUrl;
        probe(url, up -> {
            if (left[0] || !url.equals(serverUrl)) return;
            if (up) showWeb(); else showWaiting();
        });
    }

    // ---- Screen 1b: saved address, server not reachable yet --------------------
    // The address is kept. The app checks every few seconds and opens by itself
    // as soon as the server on the PC is running.

    private final android.os.Handler waitHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private Runnable waitCheck;

    private void stopWaiting() {
        if (waitCheck != null) waitHandler.removeCallbacks(waitCheck);
        waitCheck = null;
    }

    private void showWaiting() {
        stopWaiting();
        waitHandler.removeCallbacks(loadTimeout);
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(48), dp(24), dp(24));
        box.setBackgroundColor(Color.parseColor("#0D1022"));

        TextView title = new TextView(this);
        title.setText("UltraVideo");
        title.setTextSize(24);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(Color.parseColor("#EEF0FB"));
        box.addView(title);

        TextView msg = new TextView(this);
        msg.setText("Waiting for the server at\n" + serverUrl + "\n\n"
                + "The app opens by itself when the server answers.\n\n" + TIPS);
        msg.setTextSize(15);
        msg.setTextColor(Color.parseColor("#9BA2C4"));
        msg.setPadding(0, dp(12), 0, dp(16));
        box.addView(msg);

        Button retry = new Button(this);
        retry.setText("Try now");
        retry.setTextColor(Color.WHITE);
        retry.setBackgroundColor(BRAND);
        box.addView(retry, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52)));

        Button change = new Button(this);
        change.setText("Change address");
        change.setTextColor(Color.parseColor("#EEF0FB"));
        change.setBackgroundColor(Color.parseColor("#212646"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        lp.topMargin = dp(12);
        box.addView(change, lp);

        retry.setOnClickListener(v -> {
            Toast.makeText(this, "Checking…", Toast.LENGTH_SHORT).show();
            checkServer();
        });
        change.setOnClickListener(v -> showSetup(null));
        setContentView(box);

        waitCheck = this::checkServer;
        waitHandler.postDelayed(waitCheck, 3000);
    }

    private void checkServer() {
        final String url = serverUrl;
        if (waitCheck != null) waitHandler.removeCallbacks(waitCheck);
        probe(url, up -> {
            if (waitCheck == null || !url.equals(serverUrl)) return;   // user left this screen
            if (up) {
                stopWaiting();
                showWeb();
            } else {
                waitHandler.postDelayed(waitCheck, 5000);
            }
        });
    }

    // If the page has not loaded after 25 seconds, stop waiting and show the help screen.
    private final Runnable loadTimeout = () -> {
        if (webView != null && webView.getProgress() < 100) showWaiting();
    };

    // ---- Screen 2: the app from the server ------------------------------------

    private void showWeb() {
        stopWaiting();
        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0D1022"));   // no white flash while loading
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUserAgentString(s.getUserAgentString() + " VideoStudioApp");
        CookieManager.getInstance().setAcceptCookie(true);

        webView.addJavascriptInterface(new Bridge(), "VideoStudioApp");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                Uri server = Uri.parse(serverUrl);
                if (uri.getHost() != null && uri.getHost().equals(server.getHost())) return false;
                startActivity(new Intent(Intent.ACTION_VIEW, uri)); // outside links open in browser
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                waitHandler.removeCallbacks(loadTimeout);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showWaiting();   // keep the saved address; open by itself when the server is on
                }
            }
        });

        // Needed for confirm() dialogs and for choosing a photo from the phone.
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (photoCallback != null) photoCallback.onReceiveValue(null);
                photoCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("image/*");
                try {
                    startActivityForResult(Intent.createChooser(pick, "Choose a photo"), PICK_PHOTO);
                } catch (Exception e) {
                    photoCallback = null;
                    return false;
                }
                return true;
            }
        });

        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, length) ->
                download(url, contentDisposition, mimeType));

        setContentView(webView);
        webView.loadUrl(serverUrl + "/");
        waitHandler.removeCallbacks(loadTimeout);
        waitHandler.postDelayed(loadTimeout, 25000);
    }

    private void download(String url, String contentDisposition, String mimeType) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q
                && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, 1);
            Toast.makeText(this, "Please allow storage, then tap Download again", Toast.LENGTH_LONG).show();
            return;
        }
        boolean isVideo = mimeType != null && mimeType.startsWith("video");
        boolean isImage = mimeType != null && mimeType.startsWith("image");
        String stamp = String.valueOf(System.currentTimeMillis() / 1000);
        String name = isImage ? "ultravideo-picture-" + stamp + (mimeType.contains("png") ? ".png" : ".jpg")
                : (isVideo ? "ultravideo-" : "ultravideo-subtitles-") + stamp + (isVideo ? ".mp4" : ".srt");
        DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
        req.setMimeType(mimeType);
        req.setTitle(name);
        req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        req.setDestinationInExternalPublicDir(
                isImage ? Environment.DIRECTORY_PICTURES
                        : isVideo ? Environment.DIRECTORY_MOVIES : Environment.DIRECTORY_DOWNLOADS, name);
        ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(req);
        Toast.makeText(this, isImage ? "Saving picture to Pictures folder"
                        : isVideo ? "Saving video to Movies folder" : "Saving subtitles to Downloads",
                Toast.LENGTH_LONG).show();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PICK_PHOTO && photoCallback != null) {
            photoCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data));
            photoCallback = null;
        }
    }

    /** Lets the web page ask to change the server address. */
    private class Bridge {
        @JavascriptInterface
        public void changeServer() {
            runOnUiThread(() -> showSetup(null));
        }

        // Saved in the app itself, so the password stays even if the server address changes.
        @JavascriptInterface
        public String getValue(String key) {
            return prefs().getString("web_" + key, null);
        }

        @JavascriptInterface
        public void setValue(String key, String value) {
            if (value == null) prefs().edit().remove("web_" + key).apply();
            else prefs().edit().putString("web_" + key, value).apply();
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
