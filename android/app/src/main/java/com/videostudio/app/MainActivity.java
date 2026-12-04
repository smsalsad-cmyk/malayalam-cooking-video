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
 * Universal AI Video Studio: a small Android shell around the studio server.
 * First start: asks for the server address (your PC on Wi-Fi, or a cloud server).
 * Then it shows the app from that server and saves finished videos to the phone.
 */
public class MainActivity extends Activity {

    private static final String PREFS = "videostudio";
    private static final String KEY_SERVER = "server_url";
    private static final int BRAND = Color.parseColor("#B4432B");

    private static final int PICK_PHOTO = 2;

    private WebView webView;
    private String serverUrl;
    private ValueCallback<Uri[]> photoCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(BRAND);
        serverUrl = prefs().getString(KEY_SERVER, null);
        if (serverUrl == null) {
            showSetup(null);
        } else {
            showWeb();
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
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(48), dp(24), dp(24));
        box.setBackgroundColor(Color.parseColor("#FBF7F2"));

        TextView title = new TextView(this);
        title.setText("Universal AI Video Studio");
        title.setTextSize(24);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(Color.parseColor("#2A211C"));
        box.addView(title);

        TextView help = new TextView(this);
        help.setText("Type your server address.\n\n"
                + "Server on your PC (same Wi-Fi): http://192.168.1.20:8000\n"
                + "Cloud server: https://your-app.onrender.com");
        help.setTextSize(15);
        help.setTextColor(Color.parseColor("#7A6C62"));
        help.setPadding(0, dp(12), 0, dp(16));
        box.addView(help);

        if (error != null) {
            TextView err = new TextView(this);
            err.setText(error);
            err.setTextColor(Color.parseColor("#B3261E"));
            err.setPadding(0, 0, 0, dp(12));
            box.addView(err);
        }

        EditText input = new EditText(this);
        input.setHint("http://192.168.1.20:8000");
        input.setSingleLine(true);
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
            serverUrl = url;
            prefs().edit().putString(KEY_SERVER, url).apply();
            showWeb();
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

    // ---- Screen 2: the app from the server ------------------------------------

    private void showWeb() {
        webView = new WebView(this);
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
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showSetup("Cannot reach the server at " + serverUrl
                            + ".\nIs the server running, and is the phone on the same Wi-Fi?");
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
        String stamp = String.valueOf(System.currentTimeMillis() / 1000);
        String name = (isVideo ? "ai-video-" : "ai-video-subtitles-") + stamp
                + (isVideo ? ".mp4" : ".srt");
        DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
        req.setMimeType(mimeType);
        req.setTitle(name);
        req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        req.setDestinationInExternalPublicDir(
                isVideo ? Environment.DIRECTORY_MOVIES : Environment.DIRECTORY_DOWNLOADS, name);
        ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(req);
        Toast.makeText(this, isVideo ? "Saving video to Movies folder" : "Saving subtitles to Downloads",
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
