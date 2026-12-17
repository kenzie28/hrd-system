import { useState } from 'react'
import { PlusOutlined } from '@ant-design/icons'
import {
  App,
  Button,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
} from 'antd'
import axios from 'axios'
import dayjs, { type Dayjs } from 'dayjs'
import { useKaryawan, useKoreksi, useKoreksiMutations } from '../api/hooks'
import type { Koreksi, KoreksiTipe } from '../api/types'
import { KOREKSI_TIPE_OPTIONS, formatCurrency } from '../constants'

interface KoreksiFormValues {
  karyawan_id: string
  tipe: KoreksiTipe
  nominal: number
  bulan: Dayjs
  memo?: string
}

function apiErrorDetail(err: unknown, fallback: string) {
  if (!axios.isAxiosError(err)) return fallback
  const data = err.response?.data
  if (typeof data === 'string' && data.trim()) return data
  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>
    if (typeof record.detail === 'string' && record.detail.trim()) return record.detail
    const parts: string[] = []
    for (const value of Object.values(record)) {
      if (typeof value === 'string' && value.trim()) parts.push(value)
      else if (Array.isArray(value)) parts.push(value.map(String).join(' '))
    }
    if (parts.length) return parts.join(' ')
  }
  return fallback
}

export function DataKoreksiTab() {
  const { message } = App.useApp()
  const [month, setMonth] = useState(() => dayjs())
  const [karyawanId, setKaryawanId] = useState<string>()
  const { data: karyawan } = useKaryawan()
  const { data, isLoading } = useKoreksi({
    karyawan_id: karyawanId,
    bulan: month.format('YYYY-MM'),
  })
  const { create, update, remove } = useKoreksiMutations()

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<Koreksi | null>(null)
  const [form] = Form.useForm<KoreksiFormValues>()

  const karyawanOptions = (karyawan ?? []).map((k) => ({
    label: k.nama,
    value: k.karyawan_id,
  }))
  const karyawanFormOptions = (karyawan ?? []).map((k) => ({
    label: `${k.nama} (${k.karyawan_id})`,
    value: k.karyawan_id,
  }))

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({
      karyawan_id: karyawanId,
      bulan: month.startOf('month'),
    })
    setModalOpen(true)
  }

  const openEdit = (row: Koreksi) => {
    setEditing(row)
    form.setFieldsValue({
      karyawan_id: row.karyawan_id,
      tipe: row.tipe,
      nominal: row.nominal,
      bulan: dayjs(row.tanggal),
      memo: row.memo,
    })
    setModalOpen(true)
  }

  const handleSubmit = async () => {
    let values: KoreksiFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    const payload = {
      karyawan_id: values.karyawan_id,
      tipe: values.tipe,
      nominal: values.nominal,
      tanggal: values.bulan.startOf('month').format('YYYY-MM-DD'),
      memo: (values.memo ?? '').trim(),
    }
    try {
      if (editing) {
        await update.mutateAsync({ id: editing.id, ...payload })
        message.success('Koreksi diperbarui')
      } else {
        await create.mutateAsync(payload)
        message.success('Koreksi ditambahkan')
      }
      setModalOpen(false)
    } catch (err) {
      message.error(
        apiErrorDetail(err, editing ? 'Gagal memperbarui koreksi' : 'Gagal menambahkan koreksi'),
      )
    }
  }

  return (
    <>
      <Space direction="vertical" size="middle" style={{ width: '100%' }}>
        <Space wrap style={{ width: '100%', justifyContent: 'space-between' }}>
          <Space wrap>
            <Select
              placeholder="Semua karyawan"
              style={{ minWidth: 180 }}
              allowClear
              options={karyawanOptions}
              value={karyawanId}
              onChange={(value) => setKaryawanId(value ?? undefined)}
              showSearch
              optionFilterProp="label"
            />
            <DatePicker
              picker="month"
              value={month}
              onChange={(value) => value && setMonth(value)}
              allowClear={false}
            />
          </Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            Tambah Koreksi
          </Button>
        </Space>

        <Table<Koreksi>
          rowKey="id"
          size="small"
          loading={isLoading}
          dataSource={data ?? []}
          pagination={{ pageSize: 20, showSizeChanger: false }}
          scroll={{ x: true }}
          columns={[
            { title: 'ID', dataIndex: 'id', width: 70 },
            { title: 'ID Karyawan', dataIndex: 'karyawan_id', width: 120 },
            { title: 'Karyawan', dataIndex: 'karyawan_nama' },
            { title: 'Tipe', dataIndex: 'tipe_display', width: 160 },
            {
              title: 'Nominal',
              dataIndex: 'nominal',
              width: 160,
              render: (value: number) => formatCurrency(value),
            },
            { title: 'Tanggal', dataIndex: 'tanggal', width: 120 },
            {
              title: 'Memo',
              dataIndex: 'memo',
              ellipsis: true,
              render: (value: string) => value || '-',
            },
            {
              title: 'Aksi',
              width: 160,
              fixed: 'right',
              render: (_, row) => (
                <Space wrap>
                  <Button size="small" onClick={() => openEdit(row)}>
                    Edit
                  </Button>
                  <Popconfirm
                    title="Hapus koreksi ini?"
                    okText="Hapus"
                    cancelText="Batal"
                    okButtonProps={{ danger: true }}
                    onConfirm={async () => {
                      try {
                        await remove.mutateAsync(row.id)
                        message.success('Koreksi dihapus')
                      } catch (err) {
                        message.error(apiErrorDetail(err, 'Gagal menghapus koreksi'))
                      }
                    }}
                  >
                    <Button size="small" danger>
                      Hapus
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Space>

      <Modal
        title={editing ? 'Edit Koreksi' : 'Tambah Koreksi'}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={handleSubmit}
        confirmLoading={create.isPending || update.isPending}
        destroyOnHidden
        okText="Simpan"
        cancelText="Batal"
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="karyawan_id"
            label="Karyawan"
            rules={[{ required: true, message: 'Karyawan wajib diisi' }]}
          >
            <Select
              placeholder="Pilih karyawan"
              options={karyawanFormOptions}
              showSearch
              optionFilterProp="label"
            />
          </Form.Item>
          <Form.Item
            name="tipe"
            label="Tipe"
            rules={[{ required: true, message: 'Tipe wajib diisi' }]}
          >
            <Select placeholder="Pilih tipe" options={KOREKSI_TIPE_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="nominal"
            label="Nominal"
            rules={[
              {
                validator: (_, value: number | null) => {
                  if (value == null) return Promise.reject(new Error('Nominal wajib diisi'))
                  if (!Number.isSafeInteger(value)) {
                    return Promise.reject(new Error('Nominal harus bilangan bulat'))
                  }
                  return Promise.resolve()
                },
              },
            ]}
          >
            <InputNumber
              style={{ width: '100%' }}
              precision={0}
              controls={false}
              placeholder="Contoh: -50000 atau 125000"
            />
          </Form.Item>
          <Form.Item
            name="bulan"
            label="Bulan"
            extra="Disimpan sebagai tanggal 1 bulan tersebut, sama seperti import CSV."
            rules={[{ required: true, message: 'Bulan wajib diisi' }]}
          >
            <DatePicker picker="month" style={{ width: '100%' }} allowClear={false} />
          </Form.Item>
          <Form.Item name="memo" label="Memo">
            <Input.TextArea rows={3} placeholder="Opsional" />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
