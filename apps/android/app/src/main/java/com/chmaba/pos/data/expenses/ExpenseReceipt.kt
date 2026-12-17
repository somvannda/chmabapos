package com.chmaba.pos.data.expenses

import com.chmaba.pos.data.plans.ApiClient
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody

/**
 * The multipart part `POST /media/assets` expects.
 *
 * The endpoint takes a single `file: UploadFile = File(...)` field, so the part must be named
 * "file" and carry a filename and a content type - FastAPI reads both, and the stored image URL
 * inherits the filename's suffix. The expense form compresses the picked photo to JPEG before
 * calling this, so the default name and type both say jpg.
 *
 * The bytes are passed in rather than read here: reading them needs an Android ContentResolver,
 * and this stays a plain JVM function so a unit test can hold it.
 */
fun expenseReceiptPart(filename: String, mimeType: String, bytes: ByteArray): MultipartBody.Part {
    val safeName = filename.ifBlank { "receipt.jpg" }
    val type = mimeType.ifBlank { "image/jpeg" }
    return MultipartBody.Part.createFormData(
        "file",
        safeName,
        bytes.toRequestBody(type.toMediaTypeOrNull()),
    )
}

/**
 * Resolves a stored media path (`/media/companies/...`) to a URL the device can open.
 *
 * The API answers root-relative paths because the web serves media from its own host.
 * On a device a `Link` or browser needs the scheme and host too, taken from the API's own
 * base URL. Absolute URLs are returned unchanged.
 */
fun mediaUrl(raw: String?, baseUrl: String = ApiClient.BASE_URL): String? {
    val value = raw?.trim().orEmpty()
    if (value.isEmpty()) return null
    if (value.startsWith("http://", ignoreCase = true) || value.startsWith("https://", ignoreCase = true)) return value
    val origin = baseUrl.substringBefore("/api/").trimEnd('/')
    return origin + "/" + value.trimStart('/')
}
