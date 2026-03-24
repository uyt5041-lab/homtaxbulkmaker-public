import 'dart:async';
import 'dart:io';

import 'package:excel/excel.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:sqflite/sqflite.dart';

const int _exportDataStartRow = 7;
const int _standardMaxRows = 100;
const int _standardRecommendedRows = 50;
const int _bulkMinRows = 101;
const int _bulkMaxRows = 1000;

void main() {
  runApp(const HometaxNativeApp());
}

class HometaxNativeApp extends StatelessWidget {
  const HometaxNativeApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'HometaxBulkMaker Mobile',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF2563EB)),
        useMaterial3: true,
      ),
      home: const HometaxHomePage(),
    );
  }
}

class HometaxHomePage extends StatefulWidget {
  const HometaxHomePage({super.key});

  @override
  State<HometaxHomePage> createState() => _HometaxHomePageState();
}

class _HometaxHomePageState extends State<HometaxHomePage> {
  final AppDatabase _database = AppDatabase.instance;
  late final HometaxImportService _importService;
  static const MethodChannel _fileChannel = MethodChannel('hometax/file');

  final TextEditingController _itemNameController =
      TextEditingController(text: '생화');
  final TextEditingController _remarkController = TextEditingController();
  final TextEditingController _quantityController =
      TextEditingController(text: '1');
  final TextEditingController _unitPriceController =
      TextEditingController(text: '0');

  bool _loading = true;
  bool _importing = false;
  bool _exporting = false;
  String _clientSearchQuery = '';
  String _rawSearchQuery = '';
  ExportModeChoice _exportModeChoice = ExportModeChoice.auto;
  DateTime _issueDate = DateTime.now();
  Client? _selectedClient;
  int _quantity = 1;
  int _unitPrice = 0;
  DashboardStats _stats = DashboardStats.zero();
  List<Client> _clients = <Client>[];
  List<Client> _favoriteClients = <Client>[];
  List<IssueRequest> _draftIssues = <IssueRequest>[];
  List<ExportHistory> _exportHistories = <ExportHistory>[];
  List<RawInvoicePreview> _rawInvoices = <RawInvoicePreview>[];
  Set<int> _selectedIssueIds = <int>{};
  String _lastImportMessage = '';

  @override
  void initState() {
    super.initState();
    _importService = HometaxImportService(_database);
    _quantityController.addListener(_onQuantityChanged);
    _unitPriceController.addListener(_onUnitPriceChanged);
    _bootstrap();
  }

  @override
  void dispose() {
    _itemNameController.dispose();
    _remarkController.dispose();
    _quantityController.dispose();
    _unitPriceController.dispose();
    super.dispose();
  }

  Future<void> _bootstrap() async {
    await _database.open();
    await _database.seedTopFavoritesIfEmpty();
    await _reloadAll(showLoading: true);
  }

  Future<void> _reloadAll({bool showLoading = true}) async {
    if (!mounted) return;
    if (showLoading) {
      setState(() {
        _loading = true;
      });
    }

    final DashboardStats stats = await _database.loadDashboardStats();
    final List<Client> clients =
        await _database.listClients(_clientSearchQuery);
    final List<Client> favoriteClients =
        await _database.listClients('', favoritesOnly: true);
    final List<IssueRequest> drafts = await _database.listDraftIssueRequests();
    final List<ExportHistory> histories = await _database.listExportHistories();
    final List<RawInvoicePreview> rawInvoices =
        await _database.listRawInvoicePreviews(_rawSearchQuery);

    if (!mounted) return;

    setState(() {
      _stats = stats;
      _clients = clients;
      _favoriteClients = favoriteClients;
      _draftIssues = drafts;
      _exportHistories = histories;
      _rawInvoices = rawInvoices;
      _selectedClient = _resolveSelectedClient(clients);
      _selectedIssueIds = drafts.map((IssueRequest issue) => issue.id!).toSet();
      if (showLoading) {
        _loading = false;
      }
    });
  }

  Future<void> _reloadClientResults() async {
    final List<Client> clients =
        await _database.listClients(_clientSearchQuery);
    if (!mounted) return;
    setState(() {
      _clients = clients;
      _selectedClient = _resolveSelectedClient(clients);
    });
  }

  Future<void> _reloadRawResults() async {
    final List<RawInvoicePreview> rawInvoices =
        await _database.listRawInvoicePreviews(_rawSearchQuery);
    if (!mounted) return;
    setState(() {
      _rawInvoices = rawInvoices;
    });
  }

  Client? _resolveSelectedClient(List<Client> clients) {
    if (clients.isEmpty) return null;
    if (_selectedClient == null) return clients.first;
    for (final Client client in clients) {
      if (client.id == _selectedClient!.id) return client;
    }
    return clients.first;
  }

  void _onQuantityChanged() {
    final int parsed = _parseNonNegativeInt(_quantityController.text);
    if (_quantity == parsed) return;
    setState(() {
      _quantity = parsed;
    });
  }

  void _onUnitPriceChanged() {
    final int parsed = _parseNonNegativeInt(_unitPriceController.text);
    if (_unitPrice == parsed) return;
    setState(() {
      _unitPrice = parsed;
    });
  }

  int get _supplyAmount => _quantity * _unitPrice;

  Future<void> _pickAndImportFiles() async {
    setState(() {
      _importing = true;
      _lastImportMessage = '';
    });

    try {
      final FilePickerResult? picked = await FilePicker.platform.pickFiles(
        allowMultiple: true,
        withData: true,
        type: FileType.any,
      );
      if (picked == null || picked.files.isEmpty) {
        setState(() {
          _importing = false;
        });
        return;
      }

      final ImportSummary summary =
          await _importService.importFiles(picked.files);
      await _reloadAll();
      if (!mounted) return;
      setState(() {
        _importing = false;
        _lastImportMessage = summary.message;
      });
      _showMessage(summary.message);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _importing = false;
      });
      _showMessage('파일 등록 중 오류가 발생했습니다: $error', isError: true);
    }
  }

  Future<void> _saveIssueRequest() async {
    if (_selectedClient == null) {
      _showMessage('거래처를 먼저 선택해 주세요.', isError: true);
      return;
    }
    final String itemName = _itemNameController.text.trim();
    if (itemName.isEmpty) {
      _showMessage('대표품목은 필수입니다.', isError: true);
      return;
    }
    if (_quantity <= 0 || _unitPrice <= 0 || _supplyAmount <= 0) {
      _showMessage('수량/단가를 입력해 공급가액을 0보다 크게 해주세요.', isError: true);
      return;
    }

    await _database.insertIssueRequest(
      clientId: _selectedClient!.id!,
      issueDate: _issueDate,
      itemName: itemName,
      quantity: _quantity,
      unitPrice: _unitPrice,
      supplyAmount: _supplyAmount,
      remark: _remarkController.text.trim(),
    );

    _remarkController.clear();
    await _reloadAll();
    _showMessage('발행 요청을 저장했습니다.');
  }

  Future<void> _deleteIssueRequest(IssueRequest issue) async {
    await _database.deleteIssueRequest(issue.id!);
    await _reloadAll();
    _showMessage('발행 요청을 삭제했습니다.');
  }

  Future<void> _exportSelectedIssues() async {
    if (_selectedIssueIds.isEmpty) {
      _showMessage('내보낼 발행 요청을 하나 이상 선택해 주세요.', isError: true);
      return;
    }

    setState(() {
      _exporting = true;
    });
    try {
      final ExportResult result = await _database.exportIssueRequests(
        _selectedIssueIds.toList(),
        requestedMode: _exportModeChoice.value,
      );
      await _reloadAll();
      if (!mounted) return;
      setState(() {
        _exporting = false;
      });
      await _showExportActionDialog(result);
      final String tail = result.warning == null ? '' : '\n${result.warning!}';
      _showMessage('엑셀 파일을 생성했습니다(${result.exportMode}).$tail');
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _exporting = false;
      });
      _showMessage('엑셀 생성 중 오류가 발생했습니다: $error', isError: true);
    }
  }

  Future<void> _showExportActionDialog(ExportResult result) async {
    final TextEditingController fileNameController = TextEditingController(
      text: result.fileName,
    );

    final _PostExportAction? action = await showDialog<_PostExportAction>(
      context: context,
      builder: (BuildContext context) {
        return AlertDialog(
          title: const Text('내보내기 완료'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              const Text('파일명을 확인하거나 변경한 뒤 저장 또는 공유를 선택해 주세요.'),
              const SizedBox(height: 10),
              TextField(
                controller: fileNameController,
                decoration: const InputDecoration(
                  labelText: '파일명',
                  hintText: '예: hometax_export.xlsx',
                ),
              ),
            ],
          ),
          actions: <Widget>[
            TextButton(
              onPressed: () =>
                  Navigator.of(context).pop(_PostExportAction.cancel),
              child: const Text('닫기'),
            ),
            FilledButton.tonal(
              onPressed: () =>
                  Navigator.of(context).pop(_PostExportAction.save),
              child: const Text('저장'),
            ),
            FilledButton(
              onPressed: () =>
                  Navigator.of(context).pop(_PostExportAction.share),
              child: const Text('공유'),
            ),
          ],
        );
      },
    );
    if (action == null || action == _PostExportAction.cancel) {
      return;
    }

    final String requestedName = fileNameController.text.trim();
    try {
      final RenameExportResult renamed =
          await _database.renameExportHistoryFile(
        historyId: result.historyId,
        requestedFileName: requestedName,
      );
      final String savedName = await _saveFileToDownloads(
        sourcePath: renamed.filePath,
        fileName: renamed.fileName,
      );
      await _reloadAll();
      if (!mounted) return;

      if (action == _PostExportAction.share) {
        await Share.shareXFiles(
          <XFile>[XFile(renamed.filePath)],
          text: renamed.fileName,
        );
      }
      _showMessage('저장 완료: $savedName (다운로드/HometaxBulkMaker)');
    } on ExportFileAlreadyExistsError catch (_) {
      if (!mounted) return;
      final bool? openFolder = await showDialog<bool>(
        context: context,
        builder: (BuildContext context) {
          return AlertDialog(
            title: const Text('이미 저장된 파일명입니다'),
            content: const Text('같은 이름의 파일이 이미 있습니다. 저장 폴더를 열어 확인할까요?'),
            actions: <Widget>[
              TextButton(
                onPressed: () => Navigator.of(context).pop(false),
                child: const Text('취소'),
              ),
              FilledButton.tonal(
                onPressed: () => Navigator.of(context).pop(true),
                child: const Text('폴더 열기'),
              ),
            ],
          );
        },
      );

      if (openFolder == true) {
        await _openDownloadsFolder();
      }
      if (!mounted) return;
      _showMessage('같은 파일명이 이미 있어 기본 이름으로 저장되었습니다.');
    } catch (error) {
      _showMessage('저장/공유 처리 중 오류가 발생했습니다: $error', isError: true);
    }
  }

  Future<String> _saveFileToDownloads({
    required String sourcePath,
    required String fileName,
  }) async {
    if (!Platform.isAndroid) {
      return fileName;
    }
    try {
      final Map<dynamic, dynamic>? result =
          await _fileChannel.invokeMethod<Map<dynamic, dynamic>>(
        'saveFileToDownloads',
        <String, Object?>{
          'sourcePath': sourcePath,
          'fileName': fileName,
        },
      );
      final String savedName = cleanText(result?['savedFileName']?.toString());
      if (savedName.isEmpty) return fileName;
      return savedName;
    } catch (error) {
      throw StateError('다운로드 저장 실패: $error');
    }
  }

  Future<void> _openDownloadsFolder() async {
    try {
      await _fileChannel.invokeMethod<void>('openDownloads');
    } catch (_) {
      _showMessage('파일 앱에서 Downloads > HometaxBulkMaker 폴더를 열어 주세요.');
    }
  }

  Future<void> _shareExportHistory(ExportHistory history) async {
    final File file = File(history.filePath);
    if (!file.existsSync()) {
      _showMessage('파일을 찾을 수 없습니다.', isError: true);
      return;
    }
    await Share.shareXFiles(
      <XFile>[XFile(history.filePath)],
      text: history.fileName,
    );
  }

  Future<void> _deleteExportHistory(ExportHistory history) async {
    await _database.deleteExportHistory(history.id!);
    await _reloadAll();
    _showMessage('생성 히스토리를 삭제했습니다.');
  }

  Future<void> _showAddClientDialog() async {
    final TextEditingController bizNoController = TextEditingController();
    final TextEditingController companyController = TextEditingController();
    final TextEditingController ceoController = TextEditingController();
    final TextEditingController addressController = TextEditingController();
    final TextEditingController email1Controller = TextEditingController();
    final TextEditingController email2Controller = TextEditingController();

    final bool? saved = await showDialog<bool>(
      context: context,
      builder: (BuildContext context) {
        return AlertDialog(
          title: const Text('신규 거래처 추가'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: <Widget>[
                TextField(
                  controller: bizNoController,
                  keyboardType: TextInputType.number,
                  decoration:
                      const InputDecoration(labelText: '사업자번호(숫자 10자리)'),
                ),
                TextField(
                  controller: companyController,
                  decoration: const InputDecoration(labelText: '상호'),
                ),
                TextField(
                  controller: ceoController,
                  decoration: const InputDecoration(labelText: '대표자명'),
                ),
                TextField(
                  controller: addressController,
                  decoration: const InputDecoration(labelText: '주소'),
                ),
                TextField(
                  controller: email1Controller,
                  decoration: const InputDecoration(labelText: '이메일1'),
                ),
                TextField(
                  controller: email2Controller,
                  decoration: const InputDecoration(labelText: '이메일2'),
                ),
              ],
            ),
          ),
          actions: <Widget>[
            TextButton(
              onPressed: () => Navigator.of(context).pop(false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () async {
                try {
                  await _database.upsertManualClient(
                    bizNo: bizNoController.text,
                    companyName: companyController.text,
                    ceoName: ceoController.text,
                    address: addressController.text,
                    email1: email1Controller.text,
                    email2: email2Controller.text,
                  );
                  if (!context.mounted) return;
                  Navigator.of(context).pop(true);
                } catch (error) {
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('저장 실패: $error')),
                  );
                }
              },
              child: const Text('저장'),
            ),
          ],
        );
      },
    );

    if (saved == true) {
      await _reloadAll();
      _showMessage('신규 거래처를 저장했습니다.');
    }
  }

  Future<void> _applyClientSearch(String value) async {
    _clientSearchQuery = value.trim();
    await _reloadClientResults();
  }

  Future<void> _applyRawSearch(String value) async {
    _rawSearchQuery = value.trim();
    await _reloadRawResults();
  }

  Future<void> _toggleFavorite(Client client) async {
    if (client.id == null) return;
    await _database.setClientFavorite(client.id!, !client.isFavorite);
    await _reloadAll();
  }

  Future<void> _refreshTopFavorites() async {
    await _database.markTopFavorites(limit: 10);
    await _reloadAll();
    _showMessage('매출 상위 10 거래처를 즐겨찾기로 반영했습니다.');
  }

  void _adjustQuantity(int delta) {
    final int next = (_quantity + delta).clamp(0, 999999);
    _quantityController.text = next.toString();
  }

  void _adjustUnitPrice(int delta) {
    final int next = (_unitPrice + delta).clamp(0, 999999999);
    _unitPriceController.text = next.toString();
  }

  Future<void> _pickIssueDate() async {
    final DateTime now = DateTime.now();
    final DateTime? picked = await showDatePicker(
      context: context,
      initialDate: _issueDate,
      firstDate: DateTime(now.year - 10),
      lastDate: DateTime(now.year + 10),
    );
    if (picked == null) return;
    setState(() {
      _issueDate = picked;
    });
  }

  void _showMessage(String text, {bool isError = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(text),
        backgroundColor: isError ? Colors.red.shade700 : null,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final NumberFormat numberFormat = NumberFormat('#,###');
    final int selectedSupplyAmount = _draftIssues
        .where((IssueRequest issue) => _selectedIssueIds.contains(issue.id))
        .fold<int>(
            0, (int sum, IssueRequest issue) => sum + issue.supplyAmount);

    return DefaultTabController(
      length: 4,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('홈텍스 모바일(오프라인)'),
          actions: <Widget>[
            IconButton(
              onPressed: _reloadAll,
              icon: const Icon(Icons.refresh),
              tooltip: '새로고침',
            ),
          ],
          bottom: const TabBar(
            isScrollable: true,
            tabs: <Widget>[
              Tab(text: '등록탭'),
              Tab(text: '거래처/작성/생성'),
              Tab(text: '즐찾'),
              Tab(text: '원본보기'),
            ],
          ),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : SafeArea(
                child: TabBarView(
                  children: <Widget>[
                    _buildRegisterTab(numberFormat),
                    _buildWorkTab(numberFormat, selectedSupplyAmount),
                    _buildFavoritesTab(numberFormat),
                    _buildRawTab(numberFormat),
                  ],
                ),
              ),
      ),
    );
  }

  Widget _buildScrollableTab(List<Widget> children) {
    return RefreshIndicator(
      onRefresh: _reloadAll,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: children,
      ),
    );
  }

  Widget _buildRegisterTab(NumberFormat numberFormat) {
    return _buildScrollableTab(
      <Widget>[
        _buildStatsCard(numberFormat),
        const SizedBox(height: 12),
        _buildImportCard(),
      ],
    );
  }

  Widget _buildWorkTab(NumberFormat numberFormat, int selectedSupplyAmount) {
    return _buildScrollableTab(
      <Widget>[
        _buildClientCard(),
        const SizedBox(height: 12),
        _buildIssueRequestCard(numberFormat),
        const SizedBox(height: 12),
        _buildExportCard(numberFormat, selectedSupplyAmount),
      ],
    );
  }

  Widget _buildFavoritesTab(NumberFormat numberFormat) {
    return _buildScrollableTab(
      <Widget>[
        _buildFavoritesCard(numberFormat),
      ],
    );
  }

  Widget _buildRawTab(NumberFormat numberFormat) {
    return _buildScrollableTab(
      <Widget>[
        _buildRawInvoiceCard(numberFormat),
      ],
    );
  }

  Widget _buildStatsCard(NumberFormat numberFormat) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '등록 현황 보기',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text('거래처: ${_stats.clientCount}건'),
            Text('원본 계산서: ${_stats.rawCount}건'),
            Text('발행 대기: ${_stats.draftIssueCount}건'),
            Text(
                '거래누적 공급가액: ${numberFormat.format(_stats.totalSupplyAmount)}원'),
          ],
        ),
      ),
    );
  }

  Widget _buildImportCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '1. 홈텍스 엑셀파일 업로드 - 거래처/거래기록 등록하기',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            const Text(
              '여러 파일을 한 번에 선택하면 DB에 누적 등록됩니다. (.xls/.xlsx 지원, .xls는 자동 변환 시도)',
            ),
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: _importing ? null : _pickAndImportFiles,
              icon: _importing
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.upload_file),
              label: Text(_importing ? '등록 중...' : '파일 선택 후 등록'),
            ),
            if (_lastImportMessage.isNotEmpty) ...<Widget>[
              const SizedBox(height: 10),
              Text(_lastImportMessage),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildClientCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '2. 거래처 검색 또는 추가하기',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            SearchQueryField(
              labelText: '상호명, 사업자번호 또는 대표자명',
              initialValue: _clientSearchQuery,
              hintText: '입력하면 바로 결과를 갱신합니다',
              onQueryChanged: _applyClientSearch,
            ),
            const SizedBox(height: 8),
            Row(
              children: <Widget>[
                FilledButton.icon(
                  onPressed: _showAddClientDialog,
                  icon: const Icon(Icons.add),
                  label: const Text('신규 거래처 추가'),
                ),
                const SizedBox(width: 12),
                if (_selectedClient != null)
                  Expanded(
                    child: Text(
                      '선택: ${_selectedClient!.displayLabel}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            SizedBox(
              height: 220,
              child: _clients.isEmpty
                  ? const Center(child: Text('조회된 거래처가 없습니다.'))
                  : ListView.separated(
                      itemCount: _clients.length,
                      separatorBuilder: (_, __) => const Divider(height: 1),
                      itemBuilder: (BuildContext context, int index) {
                        final Client client = _clients[index];
                        final bool selected = _selectedClient?.id == client.id;
                        return ListTile(
                          title: Text(client.displayLabel),
                          subtitle: Text(
                            client.address,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                          trailing: IconButton(
                            icon: Icon(
                              client.isFavorite
                                  ? Icons.star
                                  : Icons.star_border,
                              color: client.isFavorite ? Colors.amber : null,
                            ),
                            onPressed: () => _toggleFavorite(client),
                          ),
                          selected: selected,
                          selectedTileColor: Colors.blue.shade50,
                          onTap: () {
                            setState(() {
                              _selectedClient = client;
                            });
                          },
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFavoritesCard(NumberFormat numberFormat) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '즐겨찾기 거래처',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Row(
              children: <Widget>[
                FilledButton.tonalIcon(
                  onPressed: _refreshTopFavorites,
                  icon: const Icon(Icons.auto_awesome),
                  label: const Text('매출 상위 10 자동 반영'),
                ),
              ],
            ),
            const SizedBox(height: 10),
            SizedBox(
              height: 460,
              child: _favoriteClients.isEmpty
                  ? const Center(child: Text('등록된 즐겨찾기 거래처가 없습니다.'))
                  : ListView.separated(
                      itemCount: _favoriteClients.length,
                      separatorBuilder: (_, __) => const Divider(height: 1),
                      itemBuilder: (BuildContext context, int index) {
                        final Client client = _favoriteClients[index];
                        final bool selected = _selectedClient?.id == client.id;
                        return ListTile(
                          title: Text(client.displayLabel),
                          subtitle: Text(
                            '누적 공급가액 ${numberFormat.format(client.totalSupplyAmount)}원',
                          ),
                          trailing: IconButton(
                            icon: Icon(
                              client.isFavorite
                                  ? Icons.star
                                  : Icons.star_border,
                              color: client.isFavorite ? Colors.amber : null,
                            ),
                            onPressed: () => _toggleFavorite(client),
                          ),
                          selected: selected,
                          selectedTileColor: Colors.blue.shade50,
                          onTap: () {
                            setState(() {
                              _selectedClient = client;
                            });
                            _showMessage(
                                '거래처를 선택했습니다. 거래처 탭에서 발행 요청을 저장해 주세요.');
                          },
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildIssueRequestCard(NumberFormat numberFormat) {
    final String issueDateText = DateFormat('yyyy-MM-dd').format(_issueDate);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '3. 발행 요청 작성+하기',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            if (_selectedClient == null)
              const Text('거래처를 먼저 선택해 주세요.')
            else
              Text(
                '거래처: ${_selectedClient!.displayLabel}',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            const SizedBox(height: 12),
            TextField(
              controller: _itemNameController,
              decoration: const InputDecoration(
                labelText: '대표품목*',
                hintText: '기본값: 생화',
              ),
            ),
            const SizedBox(height: 8),
            Row(
              children: <Widget>[
                Expanded(
                  child: TextField(
                    controller: _quantityController,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: '수량*'),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: () => _adjustQuantity(-1),
                  icon: const Icon(Icons.remove),
                ),
                IconButton(
                  onPressed: () => _adjustQuantity(1),
                  icon: const Icon(Icons.add),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: <Widget>[
                Expanded(
                  child: TextField(
                    controller: _unitPriceController,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: '단가*'),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: () => _adjustUnitPrice(-100000),
                  icon: const Icon(Icons.remove),
                ),
                IconButton(
                  onPressed: () => _adjustUnitPrice(100000),
                  icon: const Icon(Icons.add),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text('공급가액*: ${numberFormat.format(_supplyAmount)}원'),
            const SizedBox(height: 8),
            Row(
              children: <Widget>[
                Expanded(child: Text('발행일자: $issueDateText')),
                TextButton.icon(
                  onPressed: _pickIssueDate,
                  icon: const Icon(Icons.edit_calendar),
                  label: const Text('변경'),
                ),
              ],
            ),
            TextField(
              controller: _remarkController,
              decoration: const InputDecoration(labelText: '비고'),
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: _saveIssueRequest,
              child: const Text('저장'),
            ),
            const SizedBox(height: 12),
            const Divider(),
            const Text(
              '저장된 발행 요청 (draft)',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 220,
              child: _draftIssues.isEmpty
                  ? const Center(child: Text('저장된 발행 요청이 없습니다.'))
                  : ListView.builder(
                      itemCount: _draftIssues.length,
                      itemBuilder: (BuildContext context, int index) {
                        final IssueRequest issue = _draftIssues[index];
                        return ListTile(
                          title: Text(issue.clientDisplayLabel),
                          subtitle: Text(
                            '${issue.issueDate} | ${numberFormat.format(issue.supplyAmount)}원 | ${issue.itemName}',
                          ),
                          trailing: IconButton(
                            onPressed: () => _deleteIssueRequest(issue),
                            icon: const Icon(Icons.delete, color: Colors.red),
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildExportCard(NumberFormat numberFormat, int selectedSupplyAmount) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '4. 생성 대기 및 다운로드',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              '선택된 ${_selectedIssueIds.length}건 | 공급가액 합계 ${numberFormat.format(selectedSupplyAmount)}원',
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<ExportModeChoice>(
              initialValue: _exportModeChoice,
              decoration: const InputDecoration(labelText: '익스포트 형식'),
              items: ExportModeChoice.values
                  .map(
                    (ExportModeChoice mode) =>
                        DropdownMenuItem<ExportModeChoice>(
                      value: mode,
                      child: Text(mode.label),
                    ),
                  )
                  .toList(),
              onChanged: (ExportModeChoice? value) {
                if (value == null) return;
                setState(() {
                  _exportModeChoice = value;
                });
              },
            ),
            const SizedBox(height: 6),
            const Text(
              '자동 선택 기준: 1-100건은 일반, 101-1000건은 일반(대량)입니다. 일반은 한 번에 50건 처리 기준입니다.',
              style: TextStyle(fontSize: 12, color: Colors.black54),
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 230,
              child: _draftIssues.isEmpty
                  ? const Center(child: Text('내보낼 발행 요청이 없습니다.'))
                  : ListView.builder(
                      itemCount: _draftIssues.length,
                      itemBuilder: (BuildContext context, int index) {
                        final IssueRequest issue = _draftIssues[index];
                        final bool selected =
                            _selectedIssueIds.contains(issue.id);
                        return CheckboxListTile(
                          value: selected,
                          onChanged: (bool? checked) {
                            if (issue.id == null) return;
                            setState(() {
                              if (checked == true) {
                                _selectedIssueIds.add(issue.id!);
                              } else {
                                _selectedIssueIds.remove(issue.id!);
                              }
                            });
                          },
                          title: Text(issue.clientDisplayLabel),
                          subtitle: Text(
                            '${issue.issueDate} | ${numberFormat.format(issue.supplyAmount)}원',
                          ),
                          controlAffinity: ListTileControlAffinity.leading,
                        );
                      },
                    ),
            ),
            FilledButton.icon(
              onPressed: _exporting ? null : _exportSelectedIssues,
              icon: _exporting
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.download),
              label: Text(
                _exporting ? '생성 중...' : '홈텍스 전자계산서(일반) 엑셀파일 생성',
              ),
            ),
            const SizedBox(height: 8),
            TextButton.icon(
              onPressed: _openDownloadsFolder,
              icon: const Icon(Icons.folder_open),
              label: const Text('다운로드 폴더 열기'),
            ),
            const SizedBox(height: 14),
            const Divider(),
            const Text(
              '생성 히스토리 보기',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 200,
              child: _exportHistories.isEmpty
                  ? const Center(child: Text('생성 히스토리가 없습니다.'))
                  : ListView.builder(
                      itemCount: _exportHistories.length,
                      itemBuilder: (BuildContext context, int index) {
                        final ExportHistory history = _exportHistories[index];
                        return ListTile(
                          title: Text(history.fileName),
                          subtitle: Text(
                            '${history.createdAt} | ${history.rowCount}건 | ${numberFormat.format(history.supplyAmountSum)}원',
                          ),
                          trailing: Wrap(
                            spacing: 4,
                            children: <Widget>[
                              IconButton(
                                icon: const Icon(Icons.ios_share),
                                onPressed: () => _shareExportHistory(history),
                              ),
                              IconButton(
                                icon:
                                    const Icon(Icons.delete, color: Colors.red),
                                onPressed: () => _deleteExportHistory(history),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildRawInvoiceCard(NumberFormat numberFormat) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            const Text(
              '5. 원본 계산서 보기',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            SearchQueryField(
              labelText: '검색어 입력으로 조회',
              hintText: '거래처명, 사업자번호, 대표자명, 파일명',
              initialValue: _rawSearchQuery,
              onQueryChanged: _applyRawSearch,
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 500,
              child: _rawInvoices.isEmpty
                  ? const Center(child: Text('조회된 원본 계산서가 없습니다.'))
                  : ListView.separated(
                      itemCount: _rawInvoices.length,
                      separatorBuilder: (_, __) => const Divider(height: 1),
                      itemBuilder: (BuildContext context, int index) {
                        final RawInvoicePreview row = _rawInvoices[index];
                        return ListTile(
                          title: Text(
                            '${row.buyerCompanyName} - ${row.buyerBizNo} - ${row.buyerCeoName}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                          subtitle: Text(
                            '${row.issueDate} | ${numberFormat.format(row.supplyAmount)}원 | ${row.sourceFileName}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }
}

class AppDatabase {
  AppDatabase._();

  static final AppDatabase instance = AppDatabase._();
  Database? _db;

  Future<Database> open() async {
    if (_db != null) return _db!;
    final String dbPath = p.join(await getDatabasesPath(), 'hometax_mobile.db');
    _db = await openDatabase(
      dbPath,
      version: 3,
      onCreate: (Database db, int version) async {
        await db.execute('''
        CREATE TABLE client_master(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          biz_no TEXT NOT NULL UNIQUE,
          company_name TEXT NOT NULL,
          ceo_name TEXT NOT NULL,
          address TEXT NOT NULL,
          email1 TEXT,
          email2 TEXT,
          is_favorite INTEGER NOT NULL DEFAULT 0,
          last_seen_at TEXT,
          total_supply_amount INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        )
        ''');

        await db.execute('''
        CREATE TABLE tax_invoice_raw(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          source_file_name TEXT NOT NULL,
          row_index INTEGER NOT NULL,
          written_date TEXT,
          issue_date TEXT,
          transmit_date TEXT,
          supplier_biz_no TEXT,
          supplier_company_name TEXT,
          supplier_ceo_name TEXT,
          supplier_address TEXT,
          supplier_email TEXT,
          buyer_biz_no TEXT NOT NULL,
          buyer_company_name TEXT,
          buyer_ceo_name TEXT,
          buyer_address TEXT,
          buyer_email1 TEXT,
          buyer_email2 TEXT,
          supply_amount INTEGER NOT NULL DEFAULT 0,
          total_amount INTEGER NOT NULL DEFAULT 0,
          receipt_claim_type TEXT,
          remark TEXT,
          created_at TEXT NOT NULL
        )
        ''');
        await db.execute(
          'CREATE INDEX idx_tax_invoice_raw_buyer ON tax_invoice_raw (buyer_biz_no)',
        );

        await db.execute('''
        CREATE TABLE issue_request(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          client_id INTEGER NOT NULL,
          issue_date TEXT NOT NULL,
          item_name TEXT NOT NULL,
          quantity INTEGER NOT NULL,
          unit_price INTEGER NOT NULL,
          supply_amount INTEGER NOT NULL,
          invoice_type TEXT NOT NULL DEFAULT '05',
          receipt_claim_type TEXT NOT NULL DEFAULT '01',
          remark TEXT,
          status TEXT NOT NULL DEFAULT 'draft',
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          FOREIGN KEY(client_id) REFERENCES client_master(id)
        )
        ''');
        await db.execute(
          'CREATE INDEX idx_issue_request_status ON issue_request (status)',
        );

        await db.execute('''
        CREATE TABLE export_history(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          file_name TEXT NOT NULL,
          file_path TEXT NOT NULL,
          row_count INTEGER NOT NULL,
          supply_amount_sum INTEGER NOT NULL,
          created_at TEXT NOT NULL
        )
        ''');
      },
      onUpgrade: (Database db, int oldVersion, int newVersion) async {
        if (oldVersion < 2) {
          await db.execute(
            'ALTER TABLE tax_invoice_raw ADD COLUMN supplier_email TEXT',
          );
        }
        if (oldVersion < 3) {
          await db.execute(
            'ALTER TABLE client_master ADD COLUMN is_favorite INTEGER NOT NULL DEFAULT 0',
          );
        }
      },
    );
    return _db!;
  }

  Future<DashboardStats> loadDashboardStats() async {
    final Database db = await open();
    final int clientCount = Sqflite.firstIntValue(
            await db.rawQuery('SELECT COUNT(*) FROM client_master')) ??
        0;
    final int rawCount = Sqflite.firstIntValue(
            await db.rawQuery('SELECT COUNT(*) FROM tax_invoice_raw')) ??
        0;
    final int draftIssueCount = Sqflite.firstIntValue(
          await db.rawQuery(
            "SELECT COUNT(*) FROM issue_request WHERE status = 'draft'",
          ),
        ) ??
        0;
    final int totalSupplyAmount = Sqflite.firstIntValue(
          await db.rawQuery(
            'SELECT COALESCE(SUM(total_supply_amount), 0) FROM client_master',
          ),
        ) ??
        0;

    return DashboardStats(
      clientCount: clientCount,
      rawCount: rawCount,
      draftIssueCount: draftIssueCount,
      totalSupplyAmount: totalSupplyAmount,
    );
  }

  Future<List<Client>> listClients(
    String query, {
    bool favoritesOnly = false,
  }) async {
    final Database db = await open();
    final String trimmed = query.trim();
    final List<Map<String, Object?>> rows;
    if (trimmed.isEmpty) {
      if (favoritesOnly) {
        rows = await db.query(
          'client_master',
          where: 'is_favorite = 1',
          orderBy: 'total_supply_amount DESC, updated_at DESC',
          limit: 200,
        );
      } else {
        rows = await db.query(
          'client_master',
          orderBy: 'total_supply_amount DESC, updated_at DESC',
          limit: 200,
        );
      }
    } else {
      if (favoritesOnly) {
        rows = await db.rawQuery(
          '''
          SELECT * FROM client_master
          WHERE is_favorite = 1
            AND (company_name LIKE ? OR biz_no LIKE ? OR ceo_name LIKE ?)
          ORDER BY total_supply_amount DESC, updated_at DESC
          LIMIT 200
          ''',
          <Object?>['%$trimmed%', '%$trimmed%', '%$trimmed%'],
        );
      } else {
        rows = await db.rawQuery(
          '''
          SELECT * FROM client_master
          WHERE company_name LIKE ? OR biz_no LIKE ? OR ceo_name LIKE ?
          ORDER BY total_supply_amount DESC, updated_at DESC
          LIMIT 200
          ''',
          <Object?>['%$trimmed%', '%$trimmed%', '%$trimmed%'],
        );
      }
    }
    return rows.map(Client.fromMap).toList();
  }

  Future<void> setClientFavorite(int clientId, bool isFavorite) async {
    final Database db = await open();
    await db.update(
      'client_master',
      <String, Object?>{
        'is_favorite': isFavorite ? 1 : 0,
        'updated_at': nowIso(),
      },
      where: 'id = ?',
      whereArgs: <Object?>[clientId],
    );
  }

  Future<void> markTopFavorites({int limit = 10}) async {
    final Database db = await open();
    await db.transaction((Transaction txn) async {
      await txn.rawUpdate('UPDATE client_master SET is_favorite = 0');
      final List<Map<String, Object?>> topRows = await txn.rawQuery(
        '''
        SELECT id
        FROM client_master
        ORDER BY total_supply_amount DESC, updated_at DESC
        LIMIT ?
        ''',
        <Object?>[limit],
      );
      for (final Map<String, Object?> row in topRows) {
        final int? id = row['id'] as int?;
        if (id == null) continue;
        await txn.update(
          'client_master',
          <String, Object?>{'is_favorite': 1},
          where: 'id = ?',
          whereArgs: <Object?>[id],
        );
      }
    });
  }

  Future<void> seedTopFavoritesIfEmpty() async {
    final Database db = await open();
    final int favoriteCount = Sqflite.firstIntValue(
          await db.rawQuery(
            'SELECT COUNT(*) FROM client_master WHERE is_favorite = 1',
          ),
        ) ??
        0;
    if (favoriteCount > 0) return;
    await markTopFavorites(limit: 10);
  }

  Future<List<RawInvoicePreview>> listRawInvoicePreviews(String query) async {
    final Database db = await open();
    final String trimmed = query.trim();
    final List<Map<String, Object?>> rows;
    if (trimmed.isEmpty) {
      rows = await db.query(
        'tax_invoice_raw',
        orderBy: 'created_at DESC',
        limit: 200,
      );
    } else {
      rows = await db.rawQuery(
        '''
        SELECT *
        FROM tax_invoice_raw
        WHERE buyer_company_name LIKE ?
           OR buyer_biz_no LIKE ?
           OR buyer_ceo_name LIKE ?
           OR source_file_name LIKE ?
        ORDER BY created_at DESC
        LIMIT 200
        ''',
        <Object?>['%$trimmed%', '%$trimmed%', '%$trimmed%', '%$trimmed%'],
      );
    }
    return rows.map(RawInvoicePreview.fromMap).toList();
  }

  Future<void> upsertManualClient({
    required String bizNo,
    required String companyName,
    required String ceoName,
    required String address,
    required String email1,
    required String email2,
  }) async {
    final String normalizedBizNo = normalizeBizNo(bizNo);
    if (normalizedBizNo.length != 10) {
      throw ArgumentError('사업자번호는 숫자 10자리여야 합니다.');
    }
    if (companyName.trim().isEmpty ||
        ceoName.trim().isEmpty ||
        address.trim().isEmpty) {
      throw ArgumentError('상호, 대표자명, 주소는 필수입니다.');
    }

    final Database db = await open();
    final String now = nowIso();
    final List<Map<String, Object?>> existing = await db.query(
      'client_master',
      where: 'biz_no = ?',
      whereArgs: <Object?>[normalizedBizNo],
      limit: 1,
    );
    if (existing.isEmpty) {
      await db.insert('client_master', <String, Object?>{
        'biz_no': normalizedBizNo,
        'company_name': companyName.trim(),
        'ceo_name': ceoName.trim(),
        'address': address.trim(),
        'email1': cleanText(email1),
        'email2': cleanText(email2),
        'last_seen_at': now,
        'total_supply_amount': 0,
        'created_at': now,
        'updated_at': now,
      });
      return;
    }

    await db.update(
      'client_master',
      <String, Object?>{
        'company_name': companyName.trim(),
        'ceo_name': ceoName.trim(),
        'address': address.trim(),
        'email1': cleanText(email1),
        'email2': cleanText(email2),
        'updated_at': now,
      },
      where: 'biz_no = ?',
      whereArgs: <Object?>[normalizedBizNo],
    );
  }

  Future<IngestSummary> ingestRawRows(
    String sourceFileName,
    List<RawInvoiceRow> rows,
  ) async {
    final Database db = await open();
    int insertedRawCount = 0;
    int updatedClientCount = 0;
    final String now = nowIso();

    await db.transaction((Transaction txn) async {
      final Map<String, RawInvoiceRow> latestByBiz = <String, RawInvoiceRow>{};
      final Map<String, int> supplySumByBiz = <String, int>{};

      for (int index = 0; index < rows.length; index++) {
        final RawInvoiceRow row = rows[index];
        if (row.buyerBizNo.length != 10) continue;
        insertedRawCount += 1;

        await txn.insert('tax_invoice_raw', <String, Object?>{
          'source_file_name': sourceFileName,
          'row_index': index + 1,
          'written_date': row.writtenDate,
          'issue_date': row.issueDate,
          'transmit_date': row.transmitDate,
          'supplier_biz_no': row.supplierBizNo,
          'supplier_company_name': row.supplierCompanyName,
          'supplier_ceo_name': row.supplierCeoName,
          'supplier_address': row.supplierAddress,
          'supplier_email': row.supplierEmail,
          'buyer_biz_no': row.buyerBizNo,
          'buyer_company_name': row.buyerCompanyName,
          'buyer_ceo_name': row.buyerCeoName,
          'buyer_address': row.buyerAddress,
          'buyer_email1': row.buyerEmail1,
          'buyer_email2': row.buyerEmail2,
          'supply_amount': row.supplyAmount,
          'total_amount': row.totalAmount,
          'receipt_claim_type': row.receiptClaimType,
          'remark': row.remark,
          'created_at': now,
        });

        supplySumByBiz[row.buyerBizNo] =
            (supplySumByBiz[row.buyerBizNo] ?? 0) + row.supplyAmount;
        final RawInvoiceRow? previous = latestByBiz[row.buyerBizNo];
        if (previous == null || row.isBetterCandidateThan(previous)) {
          latestByBiz[row.buyerBizNo] = row;
        }
      }

      for (final MapEntry<String, RawInvoiceRow> entry in latestByBiz.entries) {
        final String bizNo = entry.key;
        final RawInvoiceRow latest = entry.value;
        final int supplyToAdd = supplySumByBiz[bizNo] ?? 0;
        final List<Map<String, Object?>> existing = await txn.query(
          'client_master',
          where: 'biz_no = ?',
          whereArgs: <Object?>[bizNo],
          limit: 1,
        );
        if (existing.isEmpty) {
          await txn.insert('client_master', <String, Object?>{
            'biz_no': bizNo,
            'company_name': latest.buyerCompanyName.isEmpty
                ? '상호미상'
                : latest.buyerCompanyName,
            'ceo_name':
                latest.buyerCeoName.isEmpty ? '대표미상' : latest.buyerCeoName,
            'address': latest.buyerAddress,
            'email1': latest.buyerEmail1,
            'email2': latest.buyerEmail2,
            'last_seen_at': latest.referenceDate,
            'total_supply_amount': supplyToAdd,
            'created_at': now,
            'updated_at': now,
          });
          updatedClientCount += 1;
          continue;
        }

        final Map<String, Object?> old = existing.first;
        final int oldSupply = (old['total_supply_amount'] as int?) ?? 0;
        final String oldLastSeen = (old['last_seen_at'] as String?) ?? '';
        final String nextLastSeen =
            compareDateScore(latest.referenceDate, oldLastSeen) >= 0
                ? latest.referenceDate
                : oldLastSeen;

        await txn.update(
          'client_master',
          <String, Object?>{
            'company_name': pickBetterText(
              old['company_name'] as String?,
              latest.buyerCompanyName,
            ),
            'ceo_name':
                pickBetterText(old['ceo_name'] as String?, latest.buyerCeoName),
            'address':
                pickBetterText(old['address'] as String?, latest.buyerAddress),
            'email1':
                pickBetterText(old['email1'] as String?, latest.buyerEmail1),
            'email2':
                pickBetterText(old['email2'] as String?, latest.buyerEmail2),
            'last_seen_at': nextLastSeen,
            'total_supply_amount': oldSupply + supplyToAdd,
            'updated_at': now,
          },
          where: 'biz_no = ?',
          whereArgs: <Object?>[bizNo],
        );
        updatedClientCount += 1;
      }
    });

    return IngestSummary(
      insertedRawCount: insertedRawCount,
      updatedClientCount: updatedClientCount,
    );
  }

  Future<void> insertIssueRequest({
    required int clientId,
    required DateTime issueDate,
    required String itemName,
    required int quantity,
    required int unitPrice,
    required int supplyAmount,
    required String remark,
  }) async {
    final Database db = await open();
    final String now = nowIso();
    await db.insert('issue_request', <String, Object?>{
      'client_id': clientId,
      'issue_date': DateFormat('yyyy-MM-dd').format(issueDate),
      'item_name': itemName.trim(),
      'quantity': quantity,
      'unit_price': unitPrice,
      'supply_amount': supplyAmount,
      'invoice_type': '05',
      'receipt_claim_type': '01',
      'remark': cleanText(remark),
      'status': 'draft',
      'created_at': now,
      'updated_at': now,
    });
  }

  Future<List<IssueRequest>> listDraftIssueRequests() async {
    final Database db = await open();
    final List<Map<String, Object?>> rows = await db.rawQuery(
      '''
      SELECT ir.*, cm.company_name AS client_company_name, cm.biz_no AS client_biz_no, cm.ceo_name AS client_ceo_name
      FROM issue_request ir
      JOIN client_master cm ON cm.id = ir.client_id
      WHERE ir.status = 'draft'
      ORDER BY ir.created_at ASC
      ''',
    );
    return rows.map(IssueRequest.fromMap).toList();
  }

  Future<void> deleteIssueRequest(int id) async {
    final Database db = await open();
    await db.delete('issue_request', where: 'id = ?', whereArgs: <Object?>[id]);
  }

  Future<List<ExportHistory>> listExportHistories() async {
    final Database db = await open();
    final List<Map<String, Object?>> rows = await db.query(
      'export_history',
      orderBy: 'created_at DESC',
      limit: 50,
    );
    return rows.map(ExportHistory.fromMap).toList();
  }

  Future<void> deleteExportHistory(int id) async {
    final Database db = await open();
    final List<Map<String, Object?>> rows = await db.query(
      'export_history',
      where: 'id = ?',
      whereArgs: <Object?>[id],
      limit: 1,
    );
    if (rows.isNotEmpty) {
      final String filePath = rows.first['file_path'] as String? ?? '';
      if (filePath.isNotEmpty) {
        final File file = File(filePath);
        if (file.existsSync()) {
          await file.delete();
        }
      }
    }
    await db
        .delete('export_history', where: 'id = ?', whereArgs: <Object?>[id]);
  }

  Future<RenameExportResult> renameExportHistoryFile({
    required int historyId,
    required String requestedFileName,
  }) async {
    final Database db = await open();
    final List<Map<String, Object?>> rows = await db.query(
      'export_history',
      where: 'id = ?',
      whereArgs: <Object?>[historyId],
      limit: 1,
    );
    if (rows.isEmpty) {
      throw StateError('내보내기 히스토리를 찾지 못했습니다.');
    }

    final Map<String, Object?> row = rows.first;
    final String currentPath = cleanText(row['file_path'] as String?);
    final String currentName = cleanText(row['file_name'] as String?);
    if (currentPath.isEmpty) {
      throw StateError('파일 경로를 찾지 못했습니다.');
    }

    final String nextName = normalizeExportFileName(
      requestedFileName.isEmpty ? currentName : requestedFileName,
    );
    final String directoryPath = p.dirname(currentPath);
    final String nextPath = p.join(directoryPath, nextName);

    if (p.normalize(nextPath) != p.normalize(currentPath)) {
      final File target = File(nextPath);
      if (target.existsSync()) {
        throw ExportFileAlreadyExistsError(nextName);
      }

      final File source = File(currentPath);
      if (!source.existsSync()) {
        throw StateError('원본 파일을 찾지 못했습니다.');
      }
      await source.rename(nextPath);
      await db.update(
        'export_history',
        <String, Object?>{
          'file_name': nextName,
          'file_path': nextPath,
        },
        where: 'id = ?',
        whereArgs: <Object?>[historyId],
      );
      return RenameExportResult(fileName: nextName, filePath: nextPath);
    }

    return RenameExportResult(fileName: currentName, filePath: currentPath);
  }

  Future<ExportResult> exportIssueRequests(
    List<int> issueIds, {
    String requestedMode = 'auto',
  }) async {
    if (issueIds.isEmpty) {
      throw ArgumentError('내보낼 요청이 없습니다.');
    }
    final Database db = await open();
    final String placeholders =
        List<String>.filled(issueIds.length, '?').join(',');
    final List<Map<String, Object?>> rows = await db.rawQuery(
      '''
      SELECT ir.*, cm.biz_no, cm.company_name, cm.ceo_name, cm.address, cm.email1, cm.email2
      FROM issue_request ir
      JOIN client_master cm ON cm.id = ir.client_id
      WHERE ir.id IN ($placeholders)
      ORDER BY ir.created_at ASC
      ''',
      issueIds,
    );
    if (rows.isEmpty) {
      throw StateError('선택한 발행 요청을 찾지 못했습니다.');
    }

    final List<String> validationErrors = _validateExportRows(rows);
    if (validationErrors.isNotEmpty) {
      throw StateError(validationErrors.join(' | '));
    }

    final String exportMode = resolveExportMode(issueIds.length, requestedMode);
    if (exportMode == 'standard' && issueIds.length > _standardMaxRows) {
      throw StateError('일반 형식은 최대 $_standardMaxRows건까지 지원합니다.');
    }
    if (exportMode == 'bulk' &&
        (issueIds.length < _bulkMinRows || issueIds.length > _bulkMaxRows)) {
      throw StateError('일반(대량) 형식은 $_bulkMinRows~$_bulkMaxRows건에서만 지원합니다.');
    }

    final SupplierProfile supplier = await _loadSupplierProfile(db);
    final String templateAssetPath = exportMode == 'standard'
        ? 'assets/templates/hometax_invoice_upload_template_standard.xlsx'
        : 'assets/templates/hometax_invoice_upload_template_bulk.xlsx';
    final ByteData templateData = await rootBundle.load(templateAssetPath);
    final Uint8List templateBytes = templateData.buffer.asUint8List();

    final Excel excel = Excel.decodeBytes(templateBytes);
    final String sheetName = excel.tables.keys.first;
    final Sheet sheet = excel[sheetName];
    final List<List<CellValue?>> templateRows = <List<CellValue?>>[];
    for (final Map<String, Object?> row in rows) {
      if (exportMode == 'standard') {
        templateRows.add(_buildStandardTemplateRow(row, supplier));
      } else {
        templateRows.add(_buildBulkTemplateRow(row));
      }
    }
    _writeTemplateRows(sheet, templateRows);

    final List<int>? bytes = excel.save();
    if (bytes == null) {
      throw StateError('엑셀 파일 생성에 실패했습니다.');
    }

    final Directory exportDir = await _resolveExportDirectory();
    if (!exportDir.existsSync()) {
      exportDir.createSync(recursive: true);
    }

    final String timestamp =
        DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
    final String fileName = 'hometax_mobile_${exportMode}_$timestamp.xlsx';
    final String filePath = p.join(exportDir.path, fileName);
    await File(filePath).writeAsBytes(bytes);

    final int supplyAmountSum = rows.fold<int>(
      0,
      (int sum, Map<String, Object?> row) =>
          sum + ((row['supply_amount'] as int?) ?? 0),
    );
    final String now = nowIso();
    int? historyId;
    await db.transaction((Transaction txn) async {
      historyId = await txn.insert('export_history', <String, Object?>{
        'file_name': fileName,
        'file_path': filePath,
        'row_count': rows.length,
        'supply_amount_sum': supplyAmountSum,
        'created_at': now,
      });
      await txn.rawUpdate(
        '''
        UPDATE issue_request
        SET status = 'exported', updated_at = ?
        WHERE id IN ($placeholders)
        ''',
        <Object?>[now, ...issueIds],
      );
    });

    String? warning;
    if (exportMode == 'standard' &&
        issueIds.length > _standardRecommendedRows) {
      warning =
          '일반 형식은 한 번에 $_standardRecommendedRows건 처리 기준이므로 분할 업로드를 권장합니다.';
    }

    return ExportResult(
      historyId: historyId ?? 0,
      fileName: fileName,
      filePath: filePath,
      exportMode: exportMode,
      warning: warning,
    );
  }

  Future<Directory> _resolveExportDirectory() async {
    if (Platform.isAndroid) {
      final Directory? external = await getExternalStorageDirectory();
      if (external != null) {
        return Directory(p.join(external.path, 'exports'));
      }
    }

    final Directory appDir = await getApplicationDocumentsDirectory();
    return Directory(p.join(appDir.path, 'exports'));
  }

  Future<SupplierProfile> _loadSupplierProfile(Database db) async {
    final List<Map<String, Object?>> rows = await db.rawQuery(
      '''
      SELECT supplier_biz_no, supplier_company_name, supplier_ceo_name, supplier_address, supplier_email
      FROM tax_invoice_raw
      WHERE supplier_biz_no IS NOT NULL AND supplier_biz_no != ''
      ORDER BY created_at DESC
      LIMIT 1
      ''',
    );
    if (rows.isEmpty) {
      return SupplierProfile.empty();
    }
    final Map<String, Object?> row = rows.first;
    return SupplierProfile(
      bizNo: cleanText(row['supplier_biz_no'] as String?),
      companyName: cleanText(row['supplier_company_name'] as String?),
      ceoName: cleanText(row['supplier_ceo_name'] as String?),
      address: cleanText(row['supplier_address'] as String?),
      email: cleanText(row['supplier_email'] as String?),
    );
  }
}

class HometaxImportService {
  HometaxImportService(this._database);

  final AppDatabase _database;
  static const MethodChannel _xlsParserChannel = MethodChannel('hometax/xls');

  Future<ImportSummary> importFiles(List<PlatformFile> files) async {
    int successFiles = 0;
    int skippedFiles = 0;
    int insertedRaw = 0;
    int updatedClients = 0;
    final List<String> notes = <String>[];

    for (final PlatformFile file in files) {
      final String ext = p.extension(file.name).toLowerCase();
      if (ext != '.xlsx' && ext != '.xls') {
        skippedFiles += 1;
        notes.add('${file.name}: 지원하지 않는 확장자입니다.');
        continue;
      }

      final Uint8List? rawBytes = file.bytes ?? await _readFileBytes(file.path);
      if (rawBytes == null) {
        skippedFiles += 1;
        notes.add('${file.name}: 파일 데이터를 읽지 못했습니다.');
        continue;
      }

      try {
        List<RawInvoiceRow> parsed;
        if (ext == '.xls') {
          parsed = await _parseXlsRows(rawBytes);
        } else {
          parsed = parseHometaxRows(rawBytes);
        }
        final IngestSummary summary =
            await _database.ingestRawRows(file.name, parsed);
        successFiles += 1;
        insertedRaw += summary.insertedRawCount;
        updatedClients += summary.updatedClientCount;
      } catch (error) {
        skippedFiles += 1;
        notes.add('${file.name}: 파싱 실패 ($error)');
      }
    }

    final String message =
        '등록 완료: 파일 $successFiles개, 스킵 $skippedFiles개, 원본 $insertedRaw건, 거래처 반영 $updatedClients건'
        '${notes.isEmpty ? '' : '\n${notes.join('\n')}'}';
    return ImportSummary(message: message);
  }

  Future<Uint8List?> _readFileBytes(String? path) async {
    if (path == null || path.isEmpty) return null;
    final File file = File(path);
    if (!file.existsSync()) return null;
    return file.readAsBytes();
  }

  Future<List<RawInvoiceRow>> _parseXlsRows(Uint8List bytes) async {
    if (defaultTargetPlatform != TargetPlatform.android) {
      throw StateError('.xls 파싱은 현재 안드로이드에서만 지원합니다.');
    }
    final List<dynamic>? rows =
        await _xlsParserChannel.invokeMethod<List<dynamic>>(
      'parseXls',
      <String, Object?>{'bytes': bytes},
    );
    if (rows == null || rows.isEmpty) {
      throw StateError('.xls에서 유효한 데이터 행을 찾지 못했습니다.');
    }

    return rows.map((dynamic item) {
      final Map<String, dynamic> map =
          Map<String, dynamic>.from(item as Map<dynamic, dynamic>);
      return RawInvoiceRow(
        writtenDate: _asString(map['writtenDate']),
        issueDate: _asString(map['issueDate']),
        transmitDate: _asString(map['transmitDate']),
        supplierBizNo: normalizeBizNo(_asString(map['supplierBizNo'])),
        supplierCompanyName: _asString(map['supplierCompanyName']),
        supplierCeoName: _asString(map['supplierCeoName']),
        supplierAddress: _asString(map['supplierAddress']),
        supplierEmail: _asString(map['supplierEmail']),
        buyerBizNo: normalizeBizNo(_asString(map['buyerBizNo'])),
        buyerCompanyName: _asString(map['buyerCompanyName']),
        buyerCeoName: _asString(map['buyerCeoName']),
        buyerAddress: _asString(map['buyerAddress']),
        totalAmount: _asInt(map['totalAmount']),
        supplyAmount: _asInt(map['supplyAmount']),
        receiptClaimType: _asString(map['receiptClaimType']),
        buyerEmail1: _asString(map['buyerEmail1']),
        buyerEmail2: _asString(map['buyerEmail2']),
        remark: _asString(map['remark']),
      );
    }).toList();
  }

  String _asString(Object? value) => cleanText(value?.toString());

  int _asInt(Object? value) {
    if (value is int) return value;
    if (value is double) return value.round();
    if (value is String) return parseAmount(value);
    return 0;
  }
}

List<RawInvoiceRow> parseHometaxRows(Uint8List bytes) {
  final Excel excel = Excel.decodeBytes(bytes);
  if (excel.tables.isEmpty) {
    throw StateError('시트가 비어 있습니다.');
  }
  final Sheet sheet = excel.tables.values.first;
  final List<List<Data?>> rows = sheet.rows;

  int headerRow = -1;
  for (int i = 0; i < rows.length; i++) {
    final List<String> values =
        rows[i].map<String>((Data? cell) => cellToText(cell)).toList();
    if (values.length > 13 &&
        values.any((String text) => text == '공급받는자사업자등록번호')) {
      headerRow = i;
      break;
    }
  }
  if (headerRow < 0) {
    throw StateError('헤더 행을 찾지 못했습니다.');
  }

  final List<RawInvoiceRow> parsed = <RawInvoiceRow>[];
  for (int i = headerRow + 1; i < rows.length; i++) {
    final List<Data?> row = rows[i];
    final String buyerBizNo = normalizeBizNo(cellAt(row, 9));
    if (buyerBizNo.isEmpty) continue;

    parsed.add(
      RawInvoiceRow(
        writtenDate: cellAt(row, 0),
        issueDate: cellAt(row, 2),
        transmitDate: cellAt(row, 3),
        supplierBizNo: normalizeBizNo(cellAt(row, 4)),
        supplierCompanyName: cellAt(row, 6),
        supplierCeoName: cellAt(row, 7),
        supplierAddress: cellAt(row, 8),
        supplierEmail: cleanText(cellAt(row, 21)),
        buyerBizNo: buyerBizNo,
        buyerCompanyName: cellAt(row, 11),
        buyerCeoName: cellAt(row, 12),
        buyerAddress: cellAt(row, 13),
        totalAmount: parseAmount(cellAt(row, 14)),
        supplyAmount: parseAmount(cellAt(row, 15)),
        receiptClaimType: cleanText(cellAt(row, 20)),
        buyerEmail1: cleanText(cellAt(row, 22)),
        buyerEmail2: cleanText(cellAt(row, 23)),
        remark: cleanText(cellAt(row, 19)),
      ),
    );
  }
  return parsed;
}

String resolveExportMode(int rowCount, String requestedMode) {
  if (requestedMode == 'auto') {
    return rowCount < _bulkMinRows ? 'standard' : 'bulk';
  }
  if (requestedMode != 'standard' && requestedMode != 'bulk') {
    throw ArgumentError('지원하지 않는 익스포트 형식입니다.');
  }
  return requestedMode;
}

void _writeTemplateRows(Sheet sheet, List<List<CellValue?>> rows) {
  for (int rowOffset = 0; rowOffset < rows.length; rowOffset++) {
    final int rowIndex = (_exportDataStartRow - 1) + rowOffset;
    final List<CellValue?> values = rows[rowOffset];
    for (int columnIndex = 0; columnIndex < values.length; columnIndex++) {
      sheet
          .cell(
            CellIndex.indexByColumnRow(
              columnIndex: columnIndex,
              rowIndex: rowIndex,
            ),
          )
          .value = values[columnIndex];
    }
  }
}

List<CellValue?> _itemValues(Map<String, Object?> row) {
  final String issueDate = cleanText(row['issue_date'] as String?);
  final int quantity = (row['quantity'] as int?) ?? 1;
  final int unitPrice = (row['unit_price'] as int?) ?? 0;
  final int supplyAmount = (row['supply_amount'] as int?) ?? 0;
  final String itemName = cleanText(row['item_name'] as String?);
  return <CellValue?>[
    TextCellValue(dayFromDate(issueDate)),
    TextCellValue(itemName.isEmpty ? '생화' : itemName),
    TextCellValue(''),
    IntCellValue(quantity <= 0 ? 1 : quantity),
    IntCellValue(unitPrice),
    IntCellValue(supplyAmount),
    TextCellValue(''),
  ];
}

List<CellValue?> _buildStandardTemplateRow(
  Map<String, Object?> row,
  SupplierProfile supplier,
) {
  final String issueDate = cleanText(row['issue_date'] as String?);
  final int supplyAmount = (row['supply_amount'] as int?) ?? 0;
  final String receiptClaimType =
      normalizeReceiptClaim(row['receipt_claim_type']);

  final List<CellValue?> values = <CellValue?>[
    TextCellValue('05'),
    TextCellValue(compactDate(issueDate)),
    TextCellValue(supplier.bizNo),
    TextCellValue(''),
    TextCellValue(supplier.companyName),
    TextCellValue(supplier.ceoName),
    TextCellValue(supplier.address),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(supplier.email),
    TextCellValue(cleanText(row['biz_no'] as String?)),
    TextCellValue(''),
    TextCellValue(cleanText(row['company_name'] as String?)),
    TextCellValue(cleanText(row['ceo_name'] as String?)),
    TextCellValue(cleanText(row['address'] as String?)),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(cleanText(row['email1'] as String?)),
    TextCellValue(cleanText(row['email2'] as String?)),
    IntCellValue(supplyAmount),
    TextCellValue(cleanText(row['remark'] as String?)),
  ];
  values.addAll(_itemValues(row));
  for (int i = 0; i < 3; i++) {
    values.addAll(<CellValue?>[
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
    ]);
  }
  values.addAll(<CellValue?>[
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(receiptClaimType),
  ]);
  return values;
}

List<CellValue?> _buildBulkTemplateRow(Map<String, Object?> row) {
  final String issueDate = cleanText(row['issue_date'] as String?);
  final int supplyAmount = (row['supply_amount'] as int?) ?? 0;
  final String receiptClaimType =
      normalizeReceiptClaim(row['receipt_claim_type']);

  final List<CellValue?> values = <CellValue?>[
    TextCellValue('05'),
    TextCellValue(compactDate(issueDate)),
    TextCellValue(cleanText(row['biz_no'] as String?)),
    TextCellValue(''),
    TextCellValue(cleanText(row['company_name'] as String?)),
    TextCellValue(cleanText(row['ceo_name'] as String?)),
    TextCellValue(cleanText(row['address'] as String?)),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(cleanText(row['email1'] as String?)),
    TextCellValue(cleanText(row['email2'] as String?)),
    IntCellValue(supplyAmount),
    TextCellValue(cleanText(row['remark'] as String?)),
  ];
  values.addAll(_itemValues(row));
  for (int i = 0; i < 3; i++) {
    values.addAll(<CellValue?>[
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
      TextCellValue(''),
    ]);
  }
  values.addAll(<CellValue?>[
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(''),
    TextCellValue(receiptClaimType),
  ]);
  return values;
}

enum ExportModeChoice { auto, standard, bulk }

extension ExportModeChoiceX on ExportModeChoice {
  String get value {
    switch (this) {
      case ExportModeChoice.auto:
        return 'auto';
      case ExportModeChoice.standard:
        return 'standard';
      case ExportModeChoice.bulk:
        return 'bulk';
    }
  }

  String get label {
    switch (this) {
      case ExportModeChoice.auto:
        return '자동 선택';
      case ExportModeChoice.standard:
        return '일반(1-100)';
      case ExportModeChoice.bulk:
        return '일반(대량 101-1000)';
    }
  }
}

class DashboardStats {
  DashboardStats({
    required this.clientCount,
    required this.rawCount,
    required this.draftIssueCount,
    required this.totalSupplyAmount,
  });

  final int clientCount;
  final int rawCount;
  final int draftIssueCount;
  final int totalSupplyAmount;

  factory DashboardStats.zero() {
    return DashboardStats(
      clientCount: 0,
      rawCount: 0,
      draftIssueCount: 0,
      totalSupplyAmount: 0,
    );
  }
}

class Client {
  Client({
    this.id,
    required this.bizNo,
    required this.companyName,
    required this.ceoName,
    required this.address,
    required this.email1,
    required this.email2,
    required this.isFavorite,
    required this.lastSeenAt,
    required this.totalSupplyAmount,
  });

  final int? id;
  final String bizNo;
  final String companyName;
  final String ceoName;
  final String address;
  final String email1;
  final String email2;
  final bool isFavorite;
  final String lastSeenAt;
  final int totalSupplyAmount;

  String get displayLabel => '$companyName - $bizNo - $ceoName';

  factory Client.fromMap(Map<String, Object?> map) {
    return Client(
      id: map['id'] as int?,
      bizNo: cleanText(map['biz_no'] as String?),
      companyName: cleanText(map['company_name'] as String?),
      ceoName: cleanText(map['ceo_name'] as String?),
      address: cleanText(map['address'] as String?),
      email1: cleanText(map['email1'] as String?),
      email2: cleanText(map['email2'] as String?),
      isFavorite: ((map['is_favorite'] as int?) ?? 0) == 1,
      lastSeenAt: cleanText(map['last_seen_at'] as String?),
      totalSupplyAmount: (map['total_supply_amount'] as int?) ?? 0,
    );
  }
}

class IssueRequest {
  IssueRequest({
    this.id,
    required this.clientId,
    required this.clientCompanyName,
    required this.clientBizNo,
    required this.clientCeoName,
    required this.issueDate,
    required this.itemName,
    required this.quantity,
    required this.unitPrice,
    required this.supplyAmount,
    required this.remark,
    required this.status,
  });

  final int? id;
  final int clientId;
  final String clientCompanyName;
  final String clientBizNo;
  final String clientCeoName;
  final String issueDate;
  final String itemName;
  final int quantity;
  final int unitPrice;
  final int supplyAmount;
  final String remark;
  final String status;

  String get clientDisplayLabel =>
      '$clientCompanyName - $clientBizNo - $clientCeoName';

  factory IssueRequest.fromMap(Map<String, Object?> map) {
    return IssueRequest(
      id: map['id'] as int?,
      clientId: map['client_id'] as int,
      clientCompanyName: cleanText(map['client_company_name'] as String?),
      clientBizNo: cleanText(map['client_biz_no'] as String?),
      clientCeoName: cleanText(map['client_ceo_name'] as String?),
      issueDate: cleanText(map['issue_date'] as String?),
      itemName: cleanText(map['item_name'] as String?),
      quantity: (map['quantity'] as int?) ?? 0,
      unitPrice: (map['unit_price'] as int?) ?? 0,
      supplyAmount: (map['supply_amount'] as int?) ?? 0,
      remark: cleanText(map['remark'] as String?),
      status: cleanText(map['status'] as String?),
    );
  }
}

class ExportHistory {
  ExportHistory({
    this.id,
    required this.fileName,
    required this.filePath,
    required this.rowCount,
    required this.supplyAmountSum,
    required this.createdAt,
  });

  final int? id;
  final String fileName;
  final String filePath;
  final int rowCount;
  final int supplyAmountSum;
  final String createdAt;

  factory ExportHistory.fromMap(Map<String, Object?> map) {
    return ExportHistory(
      id: map['id'] as int?,
      fileName: cleanText(map['file_name'] as String?),
      filePath: cleanText(map['file_path'] as String?),
      rowCount: (map['row_count'] as int?) ?? 0,
      supplyAmountSum: (map['supply_amount_sum'] as int?) ?? 0,
      createdAt: cleanText(map['created_at'] as String?),
    );
  }
}

class RawInvoicePreview {
  RawInvoicePreview({
    required this.sourceFileName,
    required this.issueDate,
    required this.buyerCompanyName,
    required this.buyerBizNo,
    required this.buyerCeoName,
    required this.supplyAmount,
  });

  final String sourceFileName;
  final String issueDate;
  final String buyerCompanyName;
  final String buyerBizNo;
  final String buyerCeoName;
  final int supplyAmount;

  factory RawInvoicePreview.fromMap(Map<String, Object?> map) {
    return RawInvoicePreview(
      sourceFileName: cleanText(map['source_file_name'] as String?),
      issueDate: cleanText(map['issue_date'] as String?),
      buyerCompanyName: cleanText(map['buyer_company_name'] as String?),
      buyerBizNo: cleanText(map['buyer_biz_no'] as String?),
      buyerCeoName: cleanText(map['buyer_ceo_name'] as String?),
      supplyAmount: (map['supply_amount'] as int?) ?? 0,
    );
  }
}

class SupplierProfile {
  SupplierProfile({
    required this.bizNo,
    required this.companyName,
    required this.ceoName,
    required this.address,
    required this.email,
  });

  final String bizNo;
  final String companyName;
  final String ceoName;
  final String address;
  final String email;

  factory SupplierProfile.empty() {
    return SupplierProfile(
      bizNo: '',
      companyName: '',
      ceoName: '',
      address: '',
      email: '',
    );
  }
}

class RawInvoiceRow {
  RawInvoiceRow({
    required this.writtenDate,
    required this.issueDate,
    required this.transmitDate,
    required this.supplierBizNo,
    required this.supplierCompanyName,
    required this.supplierCeoName,
    required this.supplierAddress,
    required this.supplierEmail,
    required this.buyerBizNo,
    required this.buyerCompanyName,
    required this.buyerCeoName,
    required this.buyerAddress,
    required this.totalAmount,
    required this.supplyAmount,
    required this.receiptClaimType,
    required this.buyerEmail1,
    required this.buyerEmail2,
    required this.remark,
  });

  final String writtenDate;
  final String issueDate;
  final String transmitDate;
  final String supplierBizNo;
  final String supplierCompanyName;
  final String supplierCeoName;
  final String supplierAddress;
  final String supplierEmail;
  final String buyerBizNo;
  final String buyerCompanyName;
  final String buyerCeoName;
  final String buyerAddress;
  final int totalAmount;
  final int supplyAmount;
  final String receiptClaimType;
  final String buyerEmail1;
  final String buyerEmail2;
  final String remark;

  int get dateScore => dateScoreValue(referenceDate);

  int get qualityScore {
    int score = 0;
    if (buyerEmail1.isNotEmpty) score += 2;
    if (buyerEmail2.isNotEmpty) score += 1;
    if (buyerAddress.length >= 8) score += 1;
    if (buyerCompanyName.length >= 2) score += 1;
    if (buyerCeoName.length >= 2) score += 1;
    return score;
  }

  String get referenceDate {
    if (cleanText(transmitDate).isNotEmpty) return cleanText(transmitDate);
    if (cleanText(issueDate).isNotEmpty) return cleanText(issueDate);
    return cleanText(writtenDate);
  }

  bool isBetterCandidateThan(RawInvoiceRow previous) {
    if (dateScore != previous.dateScore) {
      return dateScore > previous.dateScore;
    }
    if (qualityScore != previous.qualityScore) {
      return qualityScore > previous.qualityScore;
    }
    return buyerAddress.length > previous.buyerAddress.length;
  }
}

class ImportSummary {
  ImportSummary({required this.message});
  final String message;
}

enum _PostExportAction { save, share, cancel }

class IngestSummary {
  IngestSummary({
    required this.insertedRawCount,
    required this.updatedClientCount,
  });
  final int insertedRawCount;
  final int updatedClientCount;
}

class ExportResult {
  ExportResult({
    required this.historyId,
    required this.fileName,
    required this.filePath,
    required this.exportMode,
    this.warning,
  });
  final int historyId;
  final String fileName;
  final String filePath;
  final String exportMode;
  final String? warning;
}

class SearchQueryField extends StatefulWidget {
  const SearchQueryField({
    super.key,
    required this.labelText,
    required this.hintText,
    required this.initialValue,
    required this.onQueryChanged,
  });

  final String labelText;
  final String hintText;
  final String initialValue;
  final Future<void> Function(String value) onQueryChanged;

  @override
  State<SearchQueryField> createState() => _SearchQueryFieldState();
}

class _SearchQueryFieldState extends State<SearchQueryField> {
  late final TextEditingController _controller;
  late final FocusNode _focusNode;
  Timer? _debounce;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialValue);
    _focusNode = FocusNode();
  }

  @override
  void didUpdateWidget(covariant SearchQueryField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_focusNode.hasFocus && _controller.text != widget.initialValue) {
      _controller.text = widget.initialValue;
    }
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    _focusNode.dispose();
    super.dispose();
  }

  void _scheduleQuery(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 250), () {
      widget.onQueryChanged(value);
    });
    if (mounted) {
      setState(() {});
    }
  }

  void _submitNow() {
    _debounce?.cancel();
    widget.onQueryChanged(_controller.text);
  }

  void _clear() {
    _debounce?.cancel();
    _controller.clear();
    widget.onQueryChanged('');
    if (mounted) {
      setState(() {});
    }
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: _controller,
      focusNode: _focusNode,
      onChanged: _scheduleQuery,
      onSubmitted: (_) => _submitNow(),
      decoration: InputDecoration(
        labelText: widget.labelText,
        hintText: widget.hintText,
        suffixIcon: Row(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            IconButton(
              onPressed: _submitNow,
              icon: const Icon(Icons.search),
            ),
            IconButton(
              onPressed: _clear,
              icon: const Icon(Icons.close),
            ),
          ],
        ),
        suffixIconConstraints: const BoxConstraints(minWidth: 96),
      ),
    );
  }
}

class RenameExportResult {
  RenameExportResult({
    required this.fileName,
    required this.filePath,
  });

  final String fileName;
  final String filePath;
}

class ExportFileAlreadyExistsError implements Exception {
  ExportFileAlreadyExistsError(this.fileName);
  final String fileName;

  @override
  String toString() {
    return '같은 이름의 파일이 이미 존재합니다: $fileName';
  }
}

String cleanText(String? value) {
  if (value == null) return '';
  return value.trim();
}

String nowIso() => DateTime.now().toIso8601String();

String normalizeBizNo(String? value) {
  final String digits = (value ?? '').replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.length == 10) return digits;
  return '';
}

int _parseNonNegativeInt(String value) {
  final String digits = value.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.isEmpty) return 0;
  return int.tryParse(digits) ?? 0;
}

int parseAmount(String value) {
  final String cleaned = value.replaceAll(',', '').trim();
  if (cleaned.isEmpty) return 0;
  if (RegExp(r'^[0-9]+$').hasMatch(cleaned)) {
    return int.tryParse(cleaned) ?? 0;
  }
  final double? asDouble = double.tryParse(cleaned);
  if (asDouble == null) return 0;
  return asDouble.round();
}

String cellAt(List<Data?> row, int index) {
  if (index < 0 || index >= row.length) return '';
  return cellToText(row[index]);
}

String cellToText(Data? cell) {
  if (cell == null || cell.value == null) return '';
  final CellValue value = cell.value!;
  switch (value) {
    case TextCellValue():
      return cleanText(value.value.text);
    case IntCellValue():
      return value.value.toString();
    case DoubleCellValue():
      return value.value.toString();
    case DateCellValue():
      return DateFormat('yyyy-MM-dd').format(value.asDateTimeLocal());
    case DateTimeCellValue():
      return DateFormat('yyyy-MM-dd').format(value.asDateTimeLocal());
    case BoolCellValue():
      return value.value ? 'TRUE' : 'FALSE';
    case TimeCellValue():
      return value.toString();
    case FormulaCellValue():
      return cleanText(value.formula);
  }
}

int compareDateScore(String left, String right) {
  return dateScoreValue(left).compareTo(dateScoreValue(right));
}

int dateScoreValue(String raw) {
  final String digits = raw.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.length >= 8) {
    return int.tryParse(digits.substring(0, 8)) ?? 0;
  }
  return 0;
}

List<String> _validateExportRows(List<Map<String, Object?>> rows) {
  final List<String> errors = <String>[];
  for (int index = 0; index < rows.length; index++) {
    final Map<String, Object?> row = rows[index];
    final String bizNo = cleanText(row['biz_no'] as String?);
    final String company = cleanText(row['company_name'] as String?);
    final String ceo = cleanText(row['ceo_name'] as String?);
    final String address = cleanText(row['address'] as String?);
    final String issueDate = cleanText(row['issue_date'] as String?);
    final String itemName = cleanText(row['item_name'] as String?);
    final int supplyAmount = (row['supply_amount'] as int?) ?? 0;
    final int quantity = (row['quantity'] as int?) ?? 0;
    final int unitPrice = (row['unit_price'] as int?) ?? 0;

    final String rowPrefix =
        '${index + 1}행(${company.isEmpty ? "상호미상" : company})';
    if (bizNo.length != 10) {
      errors.add('$rowPrefix: 사업자번호 10자리가 아닙니다.');
    }
    if (company.isEmpty || ceo.isEmpty || address.isEmpty) {
      errors.add('$rowPrefix: 상호/대표자명/주소 필수값 누락.');
    }
    if (compactDate(issueDate).length != 8) {
      errors.add('$rowPrefix: 발행일자 형식 오류(YYYYMMDD).');
    }
    if (itemName.isEmpty) {
      errors.add('$rowPrefix: 대표품목 누락.');
    }
    if (supplyAmount <= 0 || quantity <= 0 || unitPrice <= 0) {
      errors.add('$rowPrefix: 수량/단가/공급가액은 0보다 커야 합니다.');
    }
  }
  return errors;
}

String pickBetterText(String? currentValue, String incomingValue) {
  final String current = cleanText(currentValue);
  final String incoming = cleanText(incomingValue);
  if (incoming.isEmpty) return current;
  if (current.isEmpty) return incoming;
  if (incoming.length > current.length) return incoming;
  return current;
}

String compactDate(String dateText) {
  final String digits = dateText.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.length >= 8) return digits.substring(0, 8);
  return digits;
}

String dayFromDate(String dateText) {
  final String compact = compactDate(dateText);
  if (compact.length < 8) return '';
  return compact.substring(6, 8);
}

String normalizeExportFileName(String rawName) {
  String name = rawName.trim();
  if (name.isEmpty) {
    name =
        'hometax_export_${DateFormat('yyyyMMdd_HHmmss').format(DateTime.now())}.xlsx';
  }
  name = name.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
  if (!name.toLowerCase().endsWith('.xlsx')) {
    name = '$name.xlsx';
  }
  return name;
}

String normalizeReceiptClaim(Object? rawValue) {
  final String value = cleanText(rawValue as String?);
  if (value == '02' || value.contains('청구')) return '02';
  return '01';
}
