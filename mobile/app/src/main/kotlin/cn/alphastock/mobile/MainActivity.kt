package cn.alphastock.mobile

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import cn.alphastock.core.AnalysisMode
import cn.alphastock.core.OfficialDeepSeekTransport
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** P0 native configuration entry. Full research workspace is delivered through P1–P9. */
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        val store = ApiCredentialStore(this)
        setContent { MaterialTheme { Surface(Modifier.fillMaxSize()) { ModelSettings(store) } } }
    }
}

@Composable
private fun ModelSettings(store: ApiCredentialStore) {
    var key by remember { mutableStateOf("") } // never save into instance-state
    var configured by remember { mutableStateOf(store.hasCredential()) }
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text("222 投研", style = MaterialTheme.typography.headlineLarge)
        Text("云端分析设置", style = MaterialTheme.typography.titleLarge)
        Text("DeepSeek 官方 API · 手机本地计算架构")
        Text("当前为移动基础开发版本。行情、完整分析和回测功能将在后续阶段迁移。")
        Text(if (configured) "已保存 API Key" else "尚未配置 API Key")
        OutlinedTextField(value = key, onValueChange = { key = it }, modifier = Modifier.fillMaxWidth(),
            enabled = !busy, singleLine = true, label = { Text("DeepSeek API Key") },
            visualTransformation = PasswordVisualTransformation())
        Text("凭据仅加密存储于当前设备；不发送给项目方。连接检查只读取官方模型列表，不提交行情或持仓。")
        Button(enabled = !busy && key.isNotBlank(), onClick = {
            try {
                store.save(key.trim()); key = ""; configured = true; result = "凭据已加密保存"
            } catch (_: Exception) { result = "保存失败，请检查输入及设备安全存储" }
        }, modifier = Modifier.fillMaxWidth()) { Text("保存") }
        Button(enabled = !busy && configured, onClick = {
            busy = true; result = "正在检查官方连接"
            scope.launch {
                try {
                    val models = withContext(Dispatchers.IO) {
                        OfficialDeepSeekTransport().models(store.load() ?: error("未配置"))
                    }
                    val available = AnalysisMode.entries.filter { it.model in models }.joinToString("、") { it.model }
                    result = if (available.isNotEmpty()) "连接成功，可用模型：" + available else "连接成功，但当前模型未出现在可用列表"
                } catch (e: CancellationException) { throw e }
                catch (_: Exception) { result = "连接检查失败，请核对网络、Key及账户权限" }
                finally { busy = false }
            }
        }, modifier = Modifier.fillMaxWidth()) { Text(if (busy) "检查中" else "检查 DeepSeek 连接") }
        OutlinedButton(enabled = !busy && configured, onClick = {
            try { store.clear(); configured = false; key = ""; result = "凭据已删除" }
            catch (_: Exception) { configured = store.hasCredential(); result = "删除失败，请重试" }
        }, modifier = Modifier.fillMaxWidth()) { Text("删除凭据") }
        if (result.isNotEmpty()) Text(result, style = MaterialTheme.typography.bodyMedium)
        HorizontalDivider()
        Text("无需自建模型服务。联网AI使用本人API额度；本地计算在没有Key时仍可运行。")
    }
}
