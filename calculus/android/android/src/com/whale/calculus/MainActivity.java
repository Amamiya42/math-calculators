package com.whale.calculus;

import android.annotation.SuppressLint;
import android.os.Build;
import android.content.res.Configuration;
import android.graphics.Color;
import android.view.Window;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.app.Activity;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.graphics.Color;

public class MainActivity extends Activity {
    private WebView web;
    private static final String LIGHT_BG = "#F3F1EB";
    private static final String DARK_BG = "#141412";
    private String pendingJs = null;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor(isNight() ? DARK_BG : LIGHT_BG));
        web.setFitsSystemWindows(true);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setTextZoom(100);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setUseWideViewPort(false);
        s.setLoadWithOverviewMode(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        web.setWebChromeClient(new WebChromeClient());
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);

        String js = getIntent() == null ? null : getIntent().getStringExtra("js");
        String b64 = getIntent() == null ? null : getIntent().getStringExtra("jsb64");
        if ((js == null || js.length() == 0) && b64 != null && b64.length() > 0) {
            try {
                js = new String(android.util.Base64.decode(b64, android.util.Base64.NO_WRAP), "UTF-8");
            } catch (Exception e) {
                js = null;
            }
        }
        if (js != null && js.length() > 0) {
            pendingJs = js;
        }

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                if (pendingJs != null) {
                    String code = pendingJs;
                    pendingJs = null;
                    view.evaluateJavascript(code, null);
                }
                applySystemTheme(view);
            }
        });

        setContentView(web);
        web.loadUrl("file:///android_asset/index.html?hostDark=" + (isNight() ? "1" : "0"));
    }


    private boolean isNight() {
        try {
            int v = android.provider.Settings.Secure.getInt(
                getContentResolver(), "ui_night_mode", -1);
            if (v == 2) {
                return true;
            }
            if (v == 1) {
                return false;
            }
        } catch (Exception ignored) {
        }
        int mode = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return mode == Configuration.UI_MODE_NIGHT_YES;
    }

    private void applySystemTheme(WebView v) {
        if (v == null) {
            return;
        }
        v.evaluateJavascript(
            "window.App && window.App.setSystemDark && window.App.setSystemDark(" + (isNight() ? "true" : "false") + ");",
            null);
        try {
            Window w = getWindow();
            if (isNight()) {
                w.setStatusBarColor(Color.parseColor(DARK_BG));
                w.setNavigationBarColor(Color.parseColor(DARK_BG));
                v.setBackgroundColor(Color.parseColor(DARK_BG));
            } else {
                w.setStatusBarColor(Color.parseColor(LIGHT_BG));
                w.setNavigationBarColor(Color.parseColor(LIGHT_BG));
                v.setBackgroundColor(Color.parseColor(LIGHT_BG));
            }
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        applySystemTheme(web);
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && web != null) {
            web.evaluateJavascript(
                "(function(){ if (window.App && App.handleBack) { return App.handleBack() ? '1' : '0'; } return '0'; })()",
                new android.webkit.ValueCallback<String>() {
                    @Override
                    public void onReceiveValue(String value) {
                        if (value == null || !value.contains("1")) {
                            finish();
                        }
                    }
                });
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }
}
