package com.example.aegis

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class ApiError(val code: Int, message: String) : Exception(message)

/** Talks to the phone API of A.E.G.I.S. on the laptop and remembers the pairing. */
class Api(context: Context) {
    private val prefs = context.getSharedPreferences("aegis", Context.MODE_PRIVATE)

    var address: String
        get() = prefs.getString("address", "") ?: ""
        set(value) = prefs.edit().putString("address", value.trim()).apply()

    var token: String
        get() = prefs.getString("token", "") ?: ""
        private set(value) = prefs.edit().putString("token", value).apply()

    val paired get() = token.isNotEmpty()

    fun unpair() {
        token = ""
    }

    suspend fun pair(code: String, name: String) {
        token = JSONObject(send("POST", "/pair", JSONObject().put("code", code.trim()).put("name", name)))
            .getString("token")
    }

    suspend fun command(text: String) = JSONObject(send("POST", "/command", JSONObject().put("text", text)))

    suspend fun confirm(id: String, approve: Boolean) =
        JSONObject(send("POST", "/confirm", JSONObject().put("confirmation_id", id).put("approve", approve)))

    suspend fun system() = JSONObject(send("GET", "/system"))

    suspend fun list(kind: String) = JSONArray(send("GET", "/$kind"))

    suspend fun create(kind: String, item: JSONObject) {
        send("POST", "/$kind", item)
    }

    /** `updatedAt` lets the laptop refuse the change if the item was edited somewhere else. */
    suspend fun update(kind: String, id: Int, item: JSONObject, updatedAt: String) {
        send("PUT", "/$kind/$id?base=" + URLEncoder.encode(updatedAt, "UTF-8"), item)
    }

    suspend fun delete(kind: String, id: Int) {
        send("DELETE", "/$kind/$id?confirm=true")
    }

    private suspend fun send(method: String, path: String, body: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val host = address.removePrefix("http://").trimEnd('/')
            val base = if (':' in host) host else "$host:8767"
            try {
                val connection = URL("http://$base/m$path").openConnection() as HttpURLConnection
                try {
                    connection.requestMethod = method
                    connection.connectTimeout = 5_000
                    connection.readTimeout = 120_000 // an AI answer can take a while
                    connection.setRequestProperty("X-Aegis-Device", token)
                    if (body != null) {
                        connection.doOutput = true
                        connection.setRequestProperty("Content-Type", "application/json")
                        connection.outputStream.use { it.write(body.toString().toByteArray()) }
                    }
                    val code = connection.responseCode
                    if (code in 200..299) {
                        connection.inputStream.bufferedReader().use { it.readText() }
                    } else {
                        val error = connection.errorStream?.bufferedReader()?.use { it.readText() } ?: ""
                        val detail = runCatching { JSONObject(error).getString("detail") }
                            .getOrDefault("Request failed ($code)")
                        throw ApiError(code, detail)
                    }
                } finally {
                    connection.disconnect()
                }
            } catch (e: IOException) {
                throw ApiError(0, "Cannot reach the laptop. Check the address and that both are on the same network.")
            }
        }
}
