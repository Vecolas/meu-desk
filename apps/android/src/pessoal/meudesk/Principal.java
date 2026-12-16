package pessoal.meudesk;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.JsResult;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * App Android: tela cheia em volta do cliente servido pelo host.
 *
 * Decisao: a interface vem do PC, como no app Windows, para app e host nunca
 * ficarem em versoes diferentes. O WebView so navega dentro do endereco
 * configurado, porque a ponte MeuDeskApp (clipboard e Downloads) fica exposta a
 * qualquer pagina que ele abrir.
 */
public class Principal extends Activity {
    private static final String TAILSCALE = "com.tailscale.ipn";
    private static final int ESCOLHER_ARQUIVO = 1;

    private FrameLayout raiz;
    private LinearLayout inicio;
    private TextView mensagem;
    private EditText campo;
    private Button conectar, ajuda;
    private WebView web;
    private ClipboardManager clip;
    private ValueCallback<Uri[]> escolha;
    private volatile String origem;
    private boolean tentando;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        clip = getSystemService(ClipboardManager.class);
        getWindow().setDecorFitsSystemWindows(false);
        getWindow().getAttributes().layoutInDisplayCutoutMode =
                WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(getColor(R.color.fundo));
        raiz.setOnApplyWindowInsetsListener((v, i) -> {
            float px = i.getInsets(WindowInsets.Type.ime()).bottom / getResources().getDisplayMetrics().density;
            if (web != null) web.evaluateJavascript("window.tecladoDoApp && tecladoDoApp(" + px + ")", null);
            // Consumido: se o WebView tambem reagisse, o teclado seria descontado duas vezes.
            return WindowInsets.CONSUMED;
        });
        setContentView(raiz);
        montarInicio();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
        else verificar(); // volta da Play Store ou do Tailscale
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) web.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean foco) {
        super.onWindowFocusChanged(foco);
        if (foco && web != null) telaCheia(true);
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true); // Voltar por engano nao derruba o acesso
    }

    // ---- tela inicial
    private void montarInicio() {
        inicio = new LinearLayout(this);
        inicio.setOrientation(LinearLayout.VERTICAL);
        TextView titulo = new TextView(this);
        titulo.setText("Meu Desk");
        titulo.setTextSize(32);
        titulo.setTypeface(Typeface.SERIF);
        titulo.setTextColor(getColor(R.color.texto));
        campo = new EditText(this);
        campo.setHint("Endereço do PC");
        campo.setSingleLine();
        campo.setTextColor(getColor(R.color.texto));
        campo.setHintTextColor(getColor(R.color.texto_fraco));
        campo.setBackgroundTintList(ColorStateList.valueOf(getColor(R.color.destaque)));
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setText(getPreferences(MODE_PRIVATE).getString("endereco", getString(R.string.endereco)));
        conectar = new Button(this);
        conectar.setText("Conectar");
        conectar.setTextColor(getColor(R.color.texto));
        conectar.setBackgroundTintList(ColorStateList.valueOf(getColor(R.color.acao)));
        conectar.setOnClickListener(v -> tentar());
        mensagem = new TextView(this);
        mensagem.setTextSize(15);
        mensagem.setTextColor(getColor(R.color.texto));
        ajuda = new Button(this);
        ajuda.setTextColor(getColor(R.color.texto));
        ajuda.setBackgroundTintList(ColorStateList.valueOf(getColor(R.color.linha)));
        for (View v : new View[]{titulo, campo, conectar, mensagem, ajuda}) {
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
            p.topMargin = dp(10);
            inicio.addView(v, p);
        }
        raiz.addView(inicio, new FrameLayout.LayoutParams(
                Math.min(dp(360), getResources().getDisplayMetrics().widthPixels - dp(40)), -2, Gravity.CENTER));
    }

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private Intent tailscale() {
        return getPackageManager().getLaunchIntentForPackage(TAILSCALE);
    }

    /** Sem o Tailscale o PC nao e alcancavel; o Android exige que a propria pessoa instale. */
    private void verificar() {
        boolean tem = tailscale() != null;
        campo.setVisibility(tem ? View.VISIBLE : View.GONE);
        conectar.setVisibility(campo.getVisibility());
        ajuda.setVisibility(tem ? View.GONE : View.VISIBLE);
        if (tem) {
            if (campo.length() == 0) mensagem.setText("Digite o endereço que o instalador mostrou no PC.");
            else tentar();
            return;
        }
        mensagem.setText("Para chegar ao seu PC, este aparelho precisa do Tailscale. Instale, entre com a mesma conta do PC e volte aqui.");
        ajuda.setText("Instalar o Tailscale");
        ajuda.setOnClickListener(v -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + TAILSCALE)));
            } catch (ActivityNotFoundException e) {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://tailscale.com/download/android")));
            }
        });
    }

    private void falhou(String texto) {
        mensagem.setText(texto);
        conectar.setEnabled(true);
    }

    private static String normalizar(String t) {
        t = t.trim();
        if (!t.contains("://")) t = "https://" + t;
        Uri u = Uri.parse(t);
        // Sem HTTPS a senha iria aberta e o video nem funciona.
        return "https".equals(u.getScheme()) && u.getHost() != null && !u.getHost().isEmpty()
                ? "https://" + u.getEncodedAuthority() : null;
    }

    private void tentar() {
        if (tentando) return;
        String o = normalizar(campo.getText().toString());
        if (o == null) {
            falhou("Endereço inválido. Use o formato https://nome-do-pc.ts.net:8443.");
            return;
        }
        tentando = true;
        conectar.setEnabled(false);
        ajuda.setVisibility(View.GONE);
        mensagem.setText("Conectando…");
        new Thread(() -> {
            String erro = null;
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(o + "/manifest.webmanifest").openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(8000);
                try (InputStream in = c.getInputStream()) {
                    if (!new String(in.readNBytes(4096), StandardCharsets.UTF_8).contains("\"Meu Desk\""))
                        erro = "Esse endereço respondeu, mas não é o Meu Desk.";
                } finally {
                    c.disconnect();
                }
            } catch (Exception e) {
                erro = "O PC não respondeu. Confira se o Tailscale está conectado, na mesma conta, nos dois aparelhos.";
            }
            String e = erro;
            runOnUiThread(() -> {
                tentando = false;
                if (isDestroyed()) return;
                if (e == null) {
                    getPreferences(MODE_PRIVATE).edit().putString("endereco", o).apply();
                    abrir(o);
                    return;
                }
                falhou(e);
                ajuda.setText("Abrir o Tailscale");
                ajuda.setOnClickListener(v -> {
                    Intent t = tailscale();
                    if (t != null) startActivity(t);
                });
                ajuda.setVisibility(View.VISIBLE);
            });
        }).start();
    }

    // ---- cliente
    private void telaCheia(boolean sim) {
        WindowInsetsController c = getWindow().getInsetsController();
        if (c == null) return;
        c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        if (sim) c.hide(WindowInsets.Type.systemBars());
        else c.show(WindowInsets.Type.systemBars());
    }

    private boolean daOrigem(Uri u) {
        return origem != null && origem.equals(u.getScheme() + "://" + u.getEncodedAuthority());
    }

    private void fecharWeb(String motivo) {
        if (web == null) return;
        raiz.removeView(web);
        web.destroy();
        web = null;
        inicio.setVisibility(View.VISIBLE);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        telaCheia(false);
        falhou(motivo);
    }

    private void abrir(String o) {
        if (web != null) return;
        origem = o;
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.fundo));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setTextZoom(100);
        web.addJavascriptInterface(new Ponte(), "MeuDeskApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !daOrigem(r.getUrl());
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) v.post(() -> fecharWeb("O PC não respondeu."));
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                fecharWeb("O Android encerrou a tela para liberar memória.");
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsBeforeUnload(WebView v, String url, String texto, JsResult r) {
                r.confirm();
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> volta, FileChooserParams p) {
                if (escolha != null) escolha.onReceiveValue(null);
                escolha = volta;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
                        .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try {
                    startActivityForResult(i, ESCOLHER_ARQUIVO);
                } catch (ActivityNotFoundException e) {
                    escolha = null;
                    return false;
                }
                return true;
            }
        });
        inicio.setVisibility(View.GONE);
        raiz.addView(web, new FrameLayout.LayoutParams(-1, -1));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        telaCheia(true);
        web.loadUrl(o + "/");
        web.requestFocus();
    }

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent dados) {
        if (pedido != ESCOLHER_ARQUIVO || escolha == null) return;
        Uri[] uris = null;
        if (resultado == RESULT_OK && dados != null) {
            ClipData varios = dados.getClipData();
            if (varios != null) {
                uris = new Uri[varios.getItemCount()];
                for (int i = 0; i < uris.length; i++) uris[i] = varios.getItemAt(i).getUri();
            } else if (dados.getData() != null) {
                uris = new Uri[]{dados.getData()};
            }
        }
        escolha.onReceiveValue(uris);
        escolha = null;
    }

    /** O que o WebView nao faz sozinho. Chamado pela pagina, fora da thread da interface. */
    private class Ponte {
        @JavascriptInterface
        public void copiar(String texto) {
            clip.setPrimaryClip(ClipData.newPlainText("Meu Desk", texto));
        }

        @JavascriptInterface
        public String colar() {
            ClipData d = clip.getPrimaryClip();
            if (d == null || d.getItemCount() == 0) return null;
            CharSequence t = d.getItemAt(0).getText();
            return t == null ? null : t.toString();
        }

        @JavascriptInterface
        public void baixar(String url, String nome) {
            Uri u = Uri.parse(url);
            if (!daOrigem(u)) return;
            getSystemService(DownloadManager.class).enqueue(new DownloadManager.Request(u)
                    .setTitle(nome)
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, nome));
        }

        @JavascriptInterface
        public boolean salvar(String nome, String tipo, String base64) {
            ContentValues v = new ContentValues();
            v.put(MediaStore.Downloads.DISPLAY_NAME, nome);
            v.put(MediaStore.Downloads.MIME_TYPE, tipo);
            Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (u == null) return false;
            try (OutputStream s = getContentResolver().openOutputStream(u)) {
                s.write(Base64.decode(base64, Base64.DEFAULT));
                return true;
            } catch (Exception e) {
                getContentResolver().delete(u, null, null);
                return false;
            }
        }
    }
}
