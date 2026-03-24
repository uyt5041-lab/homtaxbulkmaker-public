import 'package:flutter_test/flutter_test.dart';
import 'package:homtaxkbulkmaker_mobile/main.dart';

void main() {
  test('resolveExportMode auto thresholds', () {
    expect(resolveExportMode(1, 'auto'), 'standard');
    expect(resolveExportMode(100, 'auto'), 'standard');
    expect(resolveExportMode(101, 'auto'), 'bulk');
  });

  test('dateScoreValue parses YYYYMMDD from mixed text', () {
    expect(dateScoreValue('2026-03-06'), 20260306);
    expect(dateScoreValue('2026/03/06 12:00'), 20260306);
    expect(dateScoreValue(''), 0);
  });

  test('RawInvoiceRow prefers newer date first', () {
    final RawInvoiceRow oldRow = RawInvoiceRow(
      writtenDate: '2025-01-01',
      issueDate: '2025-01-01',
      transmitDate: '2025-01-01',
      supplierBizNo: '',
      supplierCompanyName: '',
      supplierCeoName: '',
      supplierAddress: '',
      supplierEmail: '',
      buyerBizNo: '1234567890',
      buyerCompanyName: 'A',
      buyerCeoName: '대표',
      buyerAddress: '서울',
      totalAmount: 100,
      supplyAmount: 100,
      receiptClaimType: '01',
      buyerEmail1: '',
      buyerEmail2: '',
      remark: '',
    );
    final RawInvoiceRow newRow = RawInvoiceRow(
      writtenDate: '2026-02-02',
      issueDate: '2026-02-02',
      transmitDate: '2026-02-02',
      supplierBizNo: '',
      supplierCompanyName: '',
      supplierCeoName: '',
      supplierAddress: '',
      supplierEmail: '',
      buyerBizNo: '1234567890',
      buyerCompanyName: 'A',
      buyerCeoName: '대표',
      buyerAddress: '서울',
      totalAmount: 100,
      supplyAmount: 100,
      receiptClaimType: '01',
      buyerEmail1: '',
      buyerEmail2: '',
      remark: '',
    );
    expect(newRow.isBetterCandidateThan(oldRow), isTrue);
    expect(oldRow.isBetterCandidateThan(newRow), isFalse);
  });

  test('RawInvoiceRow uses quality score when date is same', () {
    final RawInvoiceRow baseRow = RawInvoiceRow(
      writtenDate: '2026-02-02',
      issueDate: '2026-02-02',
      transmitDate: '2026-02-02',
      supplierBizNo: '',
      supplierCompanyName: '',
      supplierCeoName: '',
      supplierAddress: '',
      supplierEmail: '',
      buyerBizNo: '1234567890',
      buyerCompanyName: 'A',
      buyerCeoName: '대표',
      buyerAddress: '서울',
      totalAmount: 100,
      supplyAmount: 100,
      receiptClaimType: '01',
      buyerEmail1: '',
      buyerEmail2: '',
      remark: '',
    );
    final RawInvoiceRow betterRow = RawInvoiceRow(
      writtenDate: '2026-02-02',
      issueDate: '2026-02-02',
      transmitDate: '2026-02-02',
      supplierBizNo: '',
      supplierCompanyName: '',
      supplierCeoName: '',
      supplierAddress: '',
      supplierEmail: '',
      buyerBizNo: '1234567890',
      buyerCompanyName: 'A회사',
      buyerCeoName: '대표자',
      buyerAddress: '서울 강남구 삼성동 123-1',
      totalAmount: 100,
      supplyAmount: 100,
      receiptClaimType: '01',
      buyerEmail1: 'a@test.com',
      buyerEmail2: '',
      remark: '',
    );
    expect(betterRow.isBetterCandidateThan(baseRow), isTrue);
  });
}
