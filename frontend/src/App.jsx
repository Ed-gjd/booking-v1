import { useEffect, useState, useCallback } from 'react'

export default function App() {
  const [services, setServices] = useState([])
  const [bookings, setBookings] = useState([])
  const [slots, setSlots] = useState([])
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [selService, setSelService] = useState(null)
  const [selSlot, setSelSlot] = useState(null)
  const [customer, setCustomer] = useState('')
  const [phone, setPhone] = useState('')
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState({ type: '', text: '' })

  const flash = (type, text) => { setMsg({ type, text }); setTimeout(() => setMsg({ type: '', text: '' }), 3000) }

  const load = useCallback(async () => {
    const [s, b, sl] = await Promise.all([
      fetch('/api/services').then(r => r.json()),
      fetch(`/api/bookings?date=${date}`).then(r => r.json()),
      fetch(`/api/slots?date=${date}`).then(r => r.json()),
    ])
    setServices(s.services)
    setBookings(b.bookings)
    setSlots(sl.slots)
    setSelService(prev => prev || s.services[0]?.id || null)
  }, [date])

  useEffect(() => { load() }, [load])

  const submit = async () => {
    if (!selService || !selSlot || !customer.trim()) {
      flash('error', '请选服务、时段并填姓名'); return
    }
    const res = await fetch('/api/bookings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: selService, customer, phone, date,
        start_time: selSlot, note
      })
    })
    if (res.status === 409) { flash('error', '该时段已被预订，请换时间'); load(); return }
    if (res.status === 200) {
      flash('success', '预订成功！待商家确认')
      setCustomer(''); setPhone(''); setNote(''); setSelSlot(null)
      load()
    }
  }

  const setStatus = async (id, status) => {
    const res = await fetch(`/api/bookings/${id}/status?status=${status}`, { method: 'PUT' })
    if (res.status === 409) { flash('error', '该预订已被处理'); }
    load()
  }

  const delBooking = async (id) => {
    if (!confirm('删除这条预订？')) return
    await fetch(`/api/bookings/${id}`, { method: 'DELETE' })
    load()
  }

  const STATUS = { pending: { label: '待确认', cls: 'bg-amber-100 text-amber-700' }, confirmed: { label: '已确认', cls: 'bg-emerald-100 text-emerald-700' }, cancelled: { label: '已取消', cls: 'bg-slate-100 text-slate-400' } }

  return (
    <div className="min-h-screen bg-slate-50 p-6">
      <h1 className="text-2xl font-bold text-slate-800 mb-4">预约系统 💈</h1>
      {msg.text && (
        <div className={`px-3 py-2 rounded mb-4 text-sm ${msg.type === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-600'}`}>
          {msg.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* 左：预约表单 */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="font-bold text-slate-700 mb-3">新建预约</h2>

          {/* 服务选择 */}
          <div className="mb-4">
            <div className="text-xs text-slate-500 mb-2">选择服务</div>
            <div className="flex flex-wrap gap-2">
              {services.map(s => (
                <button key={s.id} onClick={() => setSelService(s.id)}
                  className={`px-3 py-2 rounded-lg text-sm font-medium border ${selService === s.id ? 'text-white' : 'bg-white text-slate-600 border-slate-200'}`}
                  style={selService === s.id ? { background: s.color, borderColor: s.color } : {}}>
                  {s.name} · {s.duration_min}min
                  <span className="block text-[10px] opacity-80">¥{s.price}</span>
                </button>
              ))}
            </div>
          </div>

          {/* 日期 */}
          <div className="mb-4">
            <div className="text-xs text-slate-500 mb-2">选择日期</div>
            <input type="date" className="ipt" value={date} onChange={e => { setDate(e.target.value); setSelSlot(null) }} />
          </div>

          {/* 时段网格 */}
          <div className="mb-4">
            <div className="text-xs text-slate-500 mb-2">选择时段（灰色不可约）</div>
            <div className="grid grid-cols-5 gap-1.5">
              {slots.map(s => (
                <button key={s.start} disabled={!s.available}
                  onClick={() => setSelSlot(s.start)}
                  className={`text-xs py-1.5 rounded border ${!s.available ? 'bg-slate-50 text-slate-300 border-slate-100 cursor-not-allowed'
                    : selSlot === s.start ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-white text-slate-600 border-slate-200 hover:border-indigo-400'}`}>
                  {s.start}
                </button>
              ))}
            </div>
          </div>

          {/* 客户信息 */}
          <div className="grid grid-cols-2 gap-2 mb-4">
            <input className="ipt" placeholder="您的姓名 *" value={customer} onChange={e => setCustomer(e.target.value)} />
            <input className="ipt" placeholder="手机号" value={phone} onChange={e => setPhone(e.target.value)} />
            <input className="ipt col-span-2" placeholder="备注" value={note} onChange={e => setNote(e.target.value)} />
          </div>

          <button className="btn btn-primary w-full py-2.5 font-bold" onClick={submit}>提交预约</button>
          {selSlot && <div className="text-xs text-slate-400 mt-2 text-center">已选：{date} {selSlot} 起</div>}
        </div>

        {/* 右：当日预订时间轴 */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="font-bold text-slate-700 mb-3">当日预订（{date}）</h2>
          {!bookings.length && <div className="text-slate-300 text-sm">今天暂无预订</div>}
          <div className="space-y-2">
            {bookings.map(b => {
              const st = STATUS[b.status] || STATUS.pending
              return (
                <div key={b.id} className="flex items-center gap-3 border border-slate-100 rounded-lg p-2.5">
                  <div className="text-sm font-bold text-slate-700 w-24">{b.start_time} <span className="text-slate-400 font-normal">-{b.end_time}</span></div>
                  <div className="flex-1">
                    <div className="text-sm font-medium">{b.service_name}</div>
                    <div className="text-xs text-slate-400">{b.customer} {b.phone}</div>
                    {b.note && <div className="text-xs text-slate-400">{b.note}</div>}
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded-full ${st.cls}`}>{st.label}</span>
                  {b.status === 'pending' && (
                    <div className="flex gap-1">
                      <button className="text-[10px] bg-emerald-50 text-emerald-600 px-2 py-1 rounded" onClick={() => setStatus(b.id, 'confirmed')}>确认</button>
                      <button className="text-[10px] bg-red-50 text-red-500 px-2 py-1 rounded" onClick={() => setStatus(b.id, 'cancelled')}>取消</button>
                    </div>
                  )}
                  <button className="text-slate-300 hover:text-red-500" onClick={() => delBooking(b.id)}>✕</button>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
