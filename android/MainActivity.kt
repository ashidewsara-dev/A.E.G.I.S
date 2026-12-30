package com.example.aegis

import android.content.ActivityNotFoundException
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

class MainActivity : ComponentActivity() {
    private var speech: TextToSpeech? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val api = Api(applicationContext)
        speech = TextToSpeech(applicationContext) {}
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = Color(0xFF35C8FF),
                    background = Color(0xFF060B14),
                    surface = Color(0xFF0E1726),
                )
            ) {
                App(api) { speech?.speak(it.take(600), TextToSpeech.QUEUE_FLUSH, null, "aegis") }
            }
        }
    }

    override fun onDestroy() {
        speech?.shutdown()
        super.onDestroy()
    }
}

data class Line(val mine: Boolean, val text: String)

@Composable
fun App(api: Api, speak: (String) -> Unit) {
    var paired by remember { mutableStateOf(api.paired) }

    // Android 17 asks the user before an app may talk to devices on the local network.
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 37) permission.launch("android.permission.ACCESS_LOCAL_NETWORK")
    }

    if (!paired) {
        PairScreen(api) { paired = true }
        return
    }

    val scope = rememberCoroutineScope()
    val messages = remember { mutableStateListOf<Line>() }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var status by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var confirmation by remember { mutableStateOf<Pair<String, String>?>(null) }
    var version by remember { mutableIntStateOf(0) }

    fun fail(e: ApiError) {
        status = e.message ?: "Something went wrong."
        if (e.code == 401) {
            api.unpair()
            paired = false
        }
    }

    fun act(action: suspend () -> Unit) {
        scope.launch {
            try {
                action()
                status = ""
            } catch (e: ApiError) {
                fail(e)
            }
            version++
        }
    }

    fun answer(result: JSONObject) {
        val text = result.optString("text")
        messages.add(Line(false, text))
        speak(text)
        val id = result.optString("confirmation_id")
        if (id.isNotEmpty() && id != "null") confirmation = id to text
    }

    fun send(text: String) {
        if (text.isBlank() || busy) return
        messages.add(Line(true, text))
        busy = true
        scope.launch {
            try {
                answer(api.command(text))
                status = ""
            } catch (e: ApiError) {
                messages.add(Line(false, e.message ?: "Failed"))
                fail(e)
            } finally {
                busy = false
            }
        }
    }

    Scaffold(
        bottomBar = {
            NavigationBar {
                listOf("Control", "Notes", "Tasks", "System").forEachIndexed { index, name ->
                    NavigationBarItem(
                        selected = tab == index,
                        onClick = { tab = index; status = "" },
                        icon = { Text(listOf("◉", "✎", "✓", "▤")[index]) },
                        label = { Text(name) },
                    )
                }
            }
        }
    ) { padding ->
        Column(Modifier.padding(padding).consumeWindowInsets(padding).imePadding().padding(16.dp).fillMaxSize()) {
            Text("A.E.G.I.S.", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.primary)
            if (status.isNotEmpty()) Text(status, color = MaterialTheme.colorScheme.error)
            Spacer(Modifier.height(8.dp))
            when (tab) {
                0 -> ControlScreen(messages, busy, ::send)
                1 -> ItemsScreen(api, "notes", version, ::act, ::fail)
                2 -> ItemsScreen(api, "tasks", version, ::act, ::fail)
                else -> SystemScreen(api, ::fail, { send(it); tab = 0 }) { api.unpair(); paired = false }
            }
        }
    }

    confirmation?.let { (id, question) ->
        fun reply(approve: Boolean) {
            confirmation = null
            act { answer(api.confirm(id, approve)) }
        }
        AlertDialog(
            onDismissRequest = { reply(false) },
            title = { Text("Please confirm") },
            text = { Text(question) },
            confirmButton = { TextButton({ reply(true) }) { Text("Yes") } },
            dismissButton = { TextButton({ reply(false) }) { Text("No") } },
        )
    }
}

@Composable
fun PairScreen(api: Api, done: () -> Unit) {
    val scope = rememberCoroutineScope()
    var address by remember { mutableStateOf(api.address) }
    var code by remember { mutableStateOf("") }
    var message by remember { mutableStateOf("") }

    Surface(Modifier.fillMaxSize()) {
        Column(Modifier.safeDrawingPadding().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Connect to your laptop", style = MaterialTheme.typography.headlineSmall)
            Text("On the laptop open A.E.G.I.S. → Settings → Phone → Pair a phone.")
            OutlinedTextField(address, { address = it }, label = { Text("Laptop address, e.g. 192.168.43.20") },
                singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(code, { code = it }, label = { Text("6-digit code") },
                singleLine = true, modifier = Modifier.fillMaxWidth())
            Button({
                api.address = address
                message = "Connecting…"
                scope.launch {
                    try {
                        api.pair(code, Build.MODEL)
                        done()
                    } catch (e: ApiError) {
                        message = e.message ?: "Failed"
                    }
                }
            }, enabled = address.isNotBlank() && code.length == 6) { Text("Pair") }
            Text(message)
        }
    }
}

@Composable
fun ColumnScope.ControlScreen(messages: List<Line>, busy: Boolean, send: (String) -> Unit) {
    var input by rememberSaveable { mutableStateOf("") }
    var voiceError by remember { mutableStateOf("") }
    val list = rememberLazyListState()
    val voice = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let(send)
    }
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) list.animateScrollToItem(messages.size - 1)
    }

    LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (messages.isEmpty()) item { Text("Try: \"open notepad\", \"add a note buy milk\", \"optimize ram\".") }
        items(messages) { line ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = if (line.mine) Arrangement.End else Arrangement.Start) {
                Card(Modifier.widthIn(max = 300.dp)) { Text(line.text, Modifier.padding(12.dp)) }
            }
        }
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (voiceError.isNotEmpty()) Text(voiceError)
    OutlinedTextField(input, { input = it }, label = { Text("Type a command") }, modifier = Modifier.fillMaxWidth())
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Button({ send(input); input = "" }, enabled = !busy && input.isNotBlank()) { Text("Send") }
        OutlinedButton({
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-US")
            try {
                voice.launch(intent)
            } catch (e: ActivityNotFoundException) {
                voiceError = "No speech recognition app on this phone."
            }
        }, enabled = !busy) { Text("🎤 Speak") }
    }
}

/** Notes and tasks, stored on the laptop and shared with the dashboard. */
@Composable
fun ColumnScope.ItemsScreen(
    api: Api,
    kind: String,
    version: Int,
    act: (suspend () -> Unit) -> Unit,
    fail: (ApiError) -> Unit,
) {
    val tasks = kind == "tasks"
    var rows by remember(kind) { mutableStateOf(listOf<JSONObject>()) }
    var editing by remember(kind) { mutableStateOf<JSONObject?>(null) }
    var removing by remember(kind) { mutableStateOf<JSONObject?>(null) }
    val idName = if (tasks) "task_id" else "note_id"

    LaunchedEffect(kind, version) {
        while (true) {
            try {
                val array = api.list(kind)
                rows = List(array.length()) { array.getJSONObject(it) }
            } catch (e: ApiError) {
                fail(e)
            }
            delay(5_000) // picks up changes made on the laptop
        }
    }

    Button({ editing = JSONObject() }) { Text(if (tasks) "Add task" else "Add note") }
    LazyColumn(Modifier.weight(1f).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(rows, key = { it.getInt(idName) }) { item ->
            Card(Modifier.fillMaxWidth()) {
                Row(Modifier.padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    val completed = item.optString("status") == "completed"
                    if (tasks) Checkbox(completed, { checked ->
                        val changed = JSONObject(item.toString()).put("status", if (checked) "completed" else "pending")
                        act { api.update(kind, item.getInt(idName), changed, item.getString("updated_at")) }
                    })
                    Column(Modifier.weight(1f).padding(horizontal = 8.dp)) {
                        Text(item.getString("title"),
                            textDecoration = if (completed) TextDecoration.LineThrough else TextDecoration.None)
                        if (!tasks) Text(item.getString("content"), style = MaterialTheme.typography.bodySmall, maxLines = 3)
                        else if (!item.isNull("due_at")) Text("Due " + item.getString("due_at").replace('T', ' ').take(16),
                            style = MaterialTheme.typography.bodySmall)
                    }
                    TextButton({ editing = item }) { Text("Edit") }
                    TextButton({ removing = item }) { Text("Delete") }
                }
            }
        }
    }

    editing?.let { item ->
        var title by remember(item) { mutableStateOf(item.optString("title")) }
        var content by remember(item) { mutableStateOf(item.optString("content")) }
        AlertDialog(
            onDismissRequest = { editing = null },
            title = { Text(if (item.has(idName)) "Edit" else "New") },
            text = {
                Column {
                    OutlinedTextField(title, { title = it.take(200) }, label = { Text("Title") })
                    if (!tasks) OutlinedTextField(content, { content = it }, label = { Text("Note") })
                }
            },
            confirmButton = {
                TextButton({
                    val changed = JSONObject(item.toString()).put("title", title.trim())
                    if (!tasks) changed.put("content", content.ifBlank { title }.trim())
                    editing = null
                    act {
                        if (item.has(idName)) api.update(kind, item.getInt(idName), changed, item.getString("updated_at"))
                        else api.create(kind, changed)
                    }
                }, enabled = title.isNotBlank()) { Text("Save") }
            },
            dismissButton = { TextButton({ editing = null }) { Text("Cancel") } },
        )
    }

    removing?.let { item ->
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text("Delete?") },
            text = { Text(item.getString("title")) },
            confirmButton = {
                TextButton({ removing = null; act { api.delete(kind, item.getInt(idName)) } }) { Text("Delete") }
            },
            dismissButton = { TextButton({ removing = null }) { Text("Cancel") } },
        )
    }
}

@Composable
fun ColumnScope.SystemScreen(api: Api, fail: (ApiError) -> Unit, command: (String) -> Unit, unpair: () -> Unit) {
    var data by remember { mutableStateOf<JSONObject?>(null) }
    LaunchedEffect(Unit) {
        while (true) {
            try {
                data = api.system()
            } catch (e: ApiError) {
                fail(e)
            }
            delay(3_000)
        }
    }

    LazyColumn(Modifier.weight(1f).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        val info = data
        if (info == null) {
            item { Text("Loading…") }
        } else {
            item { Meter("CPU", info.getDouble("cpu_percent"), "") }
            item { Meter("RAM", info.getDouble("ram_percent"), "${info.getDouble("ram_used_gb")} of ${info.getDouble("ram_total_gb")} GB") }
            item { Meter("Storage", info.getDouble("disk_percent"), "${info.getDouble("disk_free_gb")} GB free") }
            item { Button({ command("optimize ram") }) { Text("Optimize RAM") } }
            val apps = info.getJSONArray("apps")
            items(List(apps.length()) { apps.getJSONObject(it) }) { app ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("${app.getString("name")} · ${app.getInt("memory_mb")} MB", Modifier.weight(1f))
                    if (app.getBoolean("has_window")) {
                        TextButton({ command("close ${app.getString("name")}") }) { Text("Close") }
                    }
                }
            }
        }
        item { OutlinedButton(unpair) { Text("Disconnect this phone") } }
    }
}

@Composable
fun Meter(name: String, percent: Double, detail: String) {
    Column(Modifier.fillMaxWidth()) {
        Text("$name  ${percent.toInt()}%   $detail")
        LinearProgressIndicator(progress = { (percent / 100).toFloat() }, modifier = Modifier.fillMaxWidth())
    }
}
