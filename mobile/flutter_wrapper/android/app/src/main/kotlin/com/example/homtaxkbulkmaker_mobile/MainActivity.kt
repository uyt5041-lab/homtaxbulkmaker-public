package com.example.homtaxkbulkmaker_mobile

import android.app.DownloadManager
import android.content.ContentValues
import android.content.Intent
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import jxl.Sheet
import jxl.Workbook
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileInputStream

class MainActivity : FlutterActivity() {
    private val xlsChannelName = "hometax/xls"
    private val fileChannelName = "hometax/file"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, xlsChannelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "parseXls" -> {
                        val bytes = call.argument<ByteArray>("bytes")
                        if (bytes == null || bytes.isEmpty()) {
                            result.error("INVALID_ARGUMENT", "bytes is required", null)
                            return@setMethodCallHandler
                        }
                        try {
                            result.success(parseXlsRows(bytes))
                        } catch (e: Exception) {
                            result.error("XLS_PARSE_FAILED", e.message, null)
                        }
                    }
                    else -> result.notImplemented()
                }
            }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, fileChannelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "saveFileToDownloads" -> {
                        val sourcePath = call.argument<String>("sourcePath")
                        val fileName = call.argument<String>("fileName")
                        if (sourcePath.isNullOrBlank() || fileName.isNullOrBlank()) {
                            result.error("INVALID_ARGUMENT", "sourcePath and fileName are required", null)
                            return@setMethodCallHandler
                        }
                        try {
                            val savedName = saveFileToDownloads(sourcePath, fileName)
                            result.success(mapOf("savedFileName" to savedName))
                        } catch (e: Exception) {
                            result.error("SAVE_DOWNLOADS_FAILED", e.message, null)
                        }
                    }
                    "openDownloads" -> {
                        try {
                            val intent = Intent(DownloadManager.ACTION_VIEW_DOWNLOADS).apply {
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(intent)
                            result.success(null)
                        } catch (e: Exception) {
                            result.error("OPEN_FOLDER_FAILED", e.message, null)
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun saveFileToDownloads(sourcePath: String, fileName: String): String {
        val sourceFile = File(sourcePath)
        if (!sourceFile.exists()) {
            throw IllegalStateException("저장 대상 파일을 찾을 수 없습니다.")
        }

        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            saveToDownloadsByMediaStore(sourceFile, fileName)
        } else {
            saveToDownloadsByFile(sourceFile, fileName)
        }
    }

    private fun saveToDownloadsByMediaStore(sourceFile: File, fileName: String): String {
        val resolver = applicationContext.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, fileName)
            put(
                MediaStore.Downloads.MIME_TYPE,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            put(MediaStore.Downloads.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/HometaxBulkMaker")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }

        val itemUri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("다운로드 항목 생성에 실패했습니다.")

        resolver.openOutputStream(itemUri)?.use { output ->
            FileInputStream(sourceFile).use { input ->
                input.copyTo(output)
            }
        } ?: throw IllegalStateException("다운로드 출력 스트림을 열 수 없습니다.")

        values.clear()
        values.put(MediaStore.Downloads.IS_PENDING, 0)
        resolver.update(itemUri, values, null, null)
        return fileName
    }

    private fun saveToDownloadsByFile(sourceFile: File, fileName: String): String {
        val dir = File(
            Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),
            "HometaxBulkMaker"
        )
        if (!dir.exists()) {
            dir.mkdirs()
        }
        val targetFile = uniqueFile(dir, fileName)
        FileInputStream(sourceFile).use { input ->
            targetFile.outputStream().use { output ->
                input.copyTo(output)
            }
        }
        return targetFile.name
    }

    private fun uniqueFile(dir: File, fileName: String): File {
        val dot = fileName.lastIndexOf('.')
        val base = if (dot > 0) fileName.substring(0, dot) else fileName
        val ext = if (dot > 0) fileName.substring(dot) else ""
        var candidate = File(dir, fileName)
        var index = 1
        while (candidate.exists()) {
            candidate = File(dir, "${base}_${index}${ext}")
            index += 1
        }
        return candidate
    }

    private fun parseXlsRows(bytes: ByteArray): List<Map<String, Any?>> {
        val rows = mutableListOf<Map<String, Any?>>()
        val workbook = Workbook.getWorkbook(ByteArrayInputStream(bytes))
        try {
            if (workbook.numberOfSheets < 1) throw IllegalStateException("시트가 비어 있습니다.")
            val sheet = workbook.getSheet(0)
            val headerRowIndex = findHeaderRowIndex(sheet)
            if (headerRowIndex < 0) {
                throw IllegalStateException("헤더 행을 찾지 못했습니다.")
            }
            for (rowIndex in (headerRowIndex + 1) until sheet.rows) {
                val buyerBizNo = normalizeBizNo(cellText(sheet, 9, rowIndex))
                if (buyerBizNo.length != 10) continue
                rows.add(
                    mapOf(
                        "writtenDate" to cellText(sheet, 0, rowIndex),
                        "issueDate" to cellText(sheet, 2, rowIndex),
                        "transmitDate" to cellText(sheet, 3, rowIndex),
                        "supplierBizNo" to normalizeBizNo(cellText(sheet, 4, rowIndex)),
                        "supplierCompanyName" to cellText(sheet, 6, rowIndex),
                        "supplierCeoName" to cellText(sheet, 7, rowIndex),
                        "supplierAddress" to cellText(sheet, 8, rowIndex),
                        "buyerBizNo" to buyerBizNo,
                        "buyerCompanyName" to cellText(sheet, 11, rowIndex),
                        "buyerCeoName" to cellText(sheet, 12, rowIndex),
                        "buyerAddress" to cellText(sheet, 13, rowIndex),
                        "totalAmount" to parseAmount(cellText(sheet, 14, rowIndex)),
                        "supplyAmount" to parseAmount(cellText(sheet, 15, rowIndex)),
                        "receiptClaimType" to cellText(sheet, 20, rowIndex),
                        "supplierEmail" to cellText(sheet, 21, rowIndex),
                        "buyerEmail1" to cellText(sheet, 22, rowIndex),
                        "buyerEmail2" to cellText(sheet, 23, rowIndex),
                        "remark" to cellText(sheet, 19, rowIndex),
                    )
                )
            }
        } finally {
            workbook.close()
        }
        return rows
    }

    private fun findHeaderRowIndex(sheet: Sheet): Int {
        val maxScan = minOf(sheet.rows - 1, 80)
        for (index in 0..maxScan) {
            val values = mutableListOf<String>()
            val maxColumn = minOf(sheet.columns - 1, 40)
            if (maxColumn < 0) continue
            for (cellIndex in 0..maxColumn) {
                values.add(cellText(sheet, cellIndex, index))
            }
            if (values.any { it == "공급받는자사업자등록번호" }) {
                return index
            }
        }
        return -1
    }

    private fun cellText(sheet: Sheet, column: Int, row: Int): String {
        if (column < 0 || row < 0 || column >= sheet.columns || row >= sheet.rows) return ""
        return sheet.getCell(column, row).contents.trim()
    }

    private fun normalizeBizNo(value: String): String {
        val digits = value.replace(Regex("[^0-9]"), "")
        return if (digits.length == 10) digits else ""
    }

    private fun parseAmount(value: String): Int {
        val cleaned = value.replace(",", "").trim()
        if (cleaned.isEmpty()) return 0
        return cleaned.toDoubleOrNull()?.toInt() ?: 0
    }
}
