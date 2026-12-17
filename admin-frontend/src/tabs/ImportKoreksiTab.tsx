import { useState, type CSSProperties } from 'react'
import { InboxOutlined, UploadOutlined } from '@ant-design/icons'
import {
  App as AntApp,
  Alert,
  Button,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
} from 'antd'
import type { UploadFile, UploadProps } from 'antd'
import { useKoreksiImport } from '../api/hooks'
import type { KoreksiImportResult } from '../api/types'
import { ImportErrorCsvDownload } from '../components/ImportErrorCsvDownload'
import { KOREKSI_TIPE_OPTIONS, koreksiNominalColumn } from '../constants'

const NOMINAL_COLUMNS = KOREKSI_TIPE_OPTIONS.map((option) => koreksiNominalColumn(option.value))

function hasHeaderErrors(result: KoreksiImportResult) {
  return result.errors.some((e) => e.row === 0)
}

function failureSummary(result: KoreksiImportResult) {
  if (result.errors.length === 1) {
    return result.errors[0].message
  }
  if (hasHeaderErrors(result)) {
    return 'Validasi header gagal — periksa kolom wajib dan header yang diterima di bawah.'
  }
  return `Validasi data gagal pada ${result.errors.length} baris — tidak ada data disimpan.`
}

function ImportResultPanel({ result }: { result: KoreksiImportResult }) {
  if (result.ok) {
    return (
      <Alert
        type="success"
        showIcon
        message="Import berhasil"
        description={
          <>
            Total baris: {result.total_rows}, dibuat: {result.created}
          </>
        }
      />
    )
  }

  return (
    <>
      <Alert
        type="error"
        showIcon
        message="Import gagal"
        description={
          <Space direction="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text>{failureSummary(result)}</Typography.Text>
            {result.total_rows > 0 && (
              <Typography.Text type="secondary">
                Total baris diproses: {result.total_rows}. Tidak ada baris yang disimpan.
              </Typography.Text>
            )}
          </Space>
        }
      />

      {result.required_columns.length > 0 && hasHeaderErrors(result) && (
        <Alert
          style={{ marginTop: 16 }}
          type="warning"
          showIcon
          message="Kolom wajib"
          description={
            <Space size={[4, 4]} wrap>
              {result.required_columns.map((col) => (
                <Tag key={col}>{col}</Tag>
              ))}
            </Space>
          }
        />
      )}

      {result.received_headers.length > 0 && (
        <Alert
          style={{ marginTop: 16 }}
          type="info"
          showIcon
          message="Header yang diterima dari file"
          description={
            <Typography.Paragraph
              copyable
              style={{ marginBottom: 0, fontFamily: 'monospace', fontSize: 12 }}
            >
              {result.received_headers.join(', ')}
            </Typography.Paragraph>
          }
        />
      )}

      {result.errors.length > 0 && (
        <>
          <ImportErrorCsvDownload errors={result.errors} />
          <Table
            style={{ marginTop: 16 }}
            rowKey={(r) => `${r.row}-${r.message}`}
            size="small"
            pagination={{ pageSize: 20 }}
            dataSource={result.errors}
            columns={[
              {
                title: 'Baris',
                dataIndex: 'row',
                width: 90,
                render: (row: number) => (row === 0 ? 'Header' : row),
              },
              { title: 'Pesan error', dataIndex: 'message' },
            ]}
          />
        </>
      )}
    </>
  )
}

const EXAMPLE_HEADERS = ['karyawan_id', ...NOMINAL_COLUMNS, 'tanggal', 'memo']

const EXAMPLE_NOMINALS = ['-50000', '125000']
const EXAMPLE_TANGGAL = ['2026-11-01', '202611']
const EXAMPLE_MEMOS = ['Potongan seragam', '']

/** One example row per tipe, each filling only its own nominal column. */
const EXAMPLE_ROWS = [
  { row: 1, values: EXAMPLE_HEADERS, isHeader: true },
  ...NOMINAL_COLUMNS.map((_, filled) => ({
    row: filled + 2,
    values: [
      '1000001',
      ...NOMINAL_COLUMNS.map((_, i) =>
        i === filled ? EXAMPLE_NOMINALS[filled % EXAMPLE_NOMINALS.length] : '',
      ),
      EXAMPLE_TANGGAL[filled % EXAMPLE_TANGGAL.length],
      EXAMPLE_MEMOS[filled % EXAMPLE_MEMOS.length],
    ],
    isHeader: false,
  })),
]

const COL_LETTERS = EXAMPLE_HEADERS.map((_, i) => String.fromCharCode(65 + i))

const sheetCell: CSSProperties = {
  border: '1px solid #d0d7de',
  padding: '6px 10px',
  fontSize: 13,
  lineHeight: 1.4,
  textAlign: 'left',
  whiteSpace: 'nowrap',
}

const sheetCorner: CSSProperties = {
  ...sheetCell,
  background: '#e8eaed',
  width: 36,
  minWidth: 36,
  textAlign: 'center',
  color: '#5f6368',
  fontSize: 11,
  fontWeight: 500,
  userSelect: 'none',
}

const sheetColHeader: CSSProperties = {
  ...sheetCorner,
  width: 'auto',
  minWidth: 100,
}

function ContohSheet() {
  return (
    <div style={{ marginBottom: 16, overflowX: 'auto' }}>
      <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
        Contoh format (delimiter koma atau titik koma)
      </Typography.Text>
      <table
        style={{
          borderCollapse: 'collapse',
          background: '#fff',
          boxShadow: '0 1px 2px rgba(0,0,0,0.06)',
          maxWidth: '100%',
        }}
      >
        <thead>
          <tr>
            <th style={sheetCorner} />
            {COL_LETTERS.map((letter) => (
              <th key={letter} style={sheetColHeader}>
                {letter}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {EXAMPLE_ROWS.map((r) => (
            <tr key={r.row}>
              <th style={sheetCorner}>{r.row}</th>
              {r.values.map((cell, i) => (
                <td
                  key={i}
                  style={{
                    ...sheetCell,
                    fontWeight: r.isHeader ? 600 : 400,
                    background: r.isHeader ? '#f8f9fa' : '#fff',
                    fontFamily: r.isHeader
                      ? undefined
                      : 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
                  }}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ImportKoreksiTab() {
  const [fileList, setFileList] = useState<UploadFile[]>([])
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [result, setResult] = useState<KoreksiImportResult | null>(null)
  const koreksiImport = useKoreksiImport()
  const { message } = AntApp.useApp()

  const uploadProps: UploadProps = {
    accept: '.csv',
    multiple: false,
    maxCount: 1,
    fileList,
    beforeUpload: (file) => {
      setSelectedFile(file)
      setResult(null)
      return false
    },
    onChange: ({ fileList: newFileList }) => {
      setFileList(newFileList.slice(-1))
    },
    onRemove: () => {
      setFileList([])
      setSelectedFile(null)
      setResult(null)
    },
  }

  const handleUpload = async () => {
    if (!selectedFile) return

    setResult(null)
    const data = await koreksiImport.mutateAsync({ file: selectedFile })
    setResult(data)
    if (data.ok) {
      message.success(`Import berhasil: ${data.created} koreksi dibuat.`)
    }
  }

  return (
    <div>
      <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }}>
        Unggah file CSV dengan kolom{' '}
        <Typography.Text code>karyawan_id</Typography.Text>,{' '}
        {KOREKSI_TIPE_OPTIONS.map((option) => (
          <span key={option.value}>
            <Typography.Text code>{koreksiNominalColumn(option.value)}</Typography.Text> (
            {option.label}),{' '}
          </span>
        ))}
        <Typography.Text code>tanggal</Typography.Text> (
        <Typography.Text code>YYYY-MM-DD</Typography.Text>,{' '}
        <Typography.Text code>YYYY-MM</Typography.Text>, atau{' '}
        <Typography.Text code>YYYYMM</Typography.Text>), dan{' '}
        <Typography.Text code>memo</Typography.Text> (boleh kosong). Isi tepat satu kolom
        nominal per baris; kolom itu menentukan tipe koreksinya. Setiap baris menambah koreksi
        baru. Mengunggah file yang sama lagi akan membuat baris duplikat.
      </Typography.Paragraph>

      <ContohSheet />

      <Upload.Dragger {...uploadProps} disabled={koreksiImport.isPending}>
        <p className="ant-upload-drag-icon">
          <InboxOutlined />
        </p>
        <p className="ant-upload-text">Klik atau seret file CSV ke sini untuk memilih</p>
      </Upload.Dragger>

      <Space style={{ marginTop: 16 }}>
        <Button
          type="primary"
          icon={<UploadOutlined />}
          onClick={handleUpload}
          disabled={!selectedFile}
          loading={koreksiImport.isPending}
        >
          Unggah
        </Button>
      </Space>

      {result && (
        <div style={{ marginTop: 24 }}>
          <ImportResultPanel result={result} />
        </div>
      )}
    </div>
  )
}
