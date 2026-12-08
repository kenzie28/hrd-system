import { CalendarOutlined } from '@ant-design/icons'
import { useMemo, useState } from 'react'
import { Button, DatePicker, Input, Space, Table, Typography } from 'antd'
import dayjs from 'dayjs'
import { useRekapAbsensi } from '../api/hooks'
import type { RekapAbsensi } from '../api/types'

interface RekapAbsensiTabProps {
  onViewAbsensi: (karyawanId: string, bulan: string) => void
}

export function RekapAbsensiTab({ onViewAbsensi }: RekapAbsensiTabProps) {
  const [month, setMonth] = useState(() => dayjs())
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const bulan = month.format('YYYY-MM')
  const { data, isLoading } = useRekapAbsensi(bulan)

  const needle = query.trim().toLowerCase()
  const rows = useMemo(() => {
    const source = data ?? []
    if (!needle) return source
    return source.filter(
      (row) =>
        row.karyawan_nama.toLowerCase().includes(needle) ||
        row.karyawan_id.toLowerCase().includes(needle),
    )
  }, [data, needle])

  return (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Space wrap>
        <DatePicker
          picker="month"
          value={month}
          onChange={(value) => {
            if (!value) return
            setMonth(value)
            setPage(1)
          }}
          allowClear={false}
        />
        <Input.Search
          allowClear
          placeholder="Cari nama atau ID karyawan"
          style={{ width: 280 }}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value)
            setPage(1)
          }}
        />
      </Space>

      <Table<RekapAbsensi>
        rowKey="id"
        size="small"
        loading={isLoading}
        dataSource={rows}
        pagination={{
          current: page,
          pageSize: 20,
          showSizeChanger: false,
          onChange: setPage,
        }}
        scroll={{ x: 'max-content' }}
        locale={{
          emptyText: needle
            ? 'Tidak ada karyawan yang cocok.'
            : 'Belum ada rekap otomatis untuk bulan ini.',
        }}
        expandable={{
          rowExpandable: (record) => record.catatan.length > 0,
          expandedRowRender: (record) => (
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {record.catatan.map((note) => (
                <li key={note.id}>
                  <Typography.Text>
                    {note.tanggal ?? '—'} — {note.pesan}
                  </Typography.Text>
                </li>
              ))}
            </ul>
          ),
        }}
        columns={[
          {
            title: 'Karyawan',
            render: (_, record) => `${record.karyawan_nama} (${record.karyawan_id})`,
          },
          { title: 'Hadir', dataIndex: 'hari_hadir', width: 80 },
          { title: 'Telat', dataIndex: 'hari_telat', width: 80 },
          { title: 'Alpa', dataIndex: 'hari_alpa', width: 80 },
          { title: 'Pulang Cepat', dataIndex: 'hari_keluar_cepat', width: 120 },
          { title: 'Menit Telat', dataIndex: 'total_menit_telat', width: 110 },
          { title: 'Menit Lembur', dataIndex: 'total_menit_lembur', width: 120 },
          {
            title: 'Aksi',
            width: 140,
            fixed: 'right',
            render: (_, record) => (
              <Button
                size="small"
                icon={<CalendarOutlined />}
                onClick={() => onViewAbsensi(record.karyawan_id, bulan)}
              >
                Lihat Absensi
              </Button>
            ),
          },
        ]}
      />
    </Space>
  )
}
