import { useNavigate } from 'react-router-dom'
import {
  BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine,
  RadialBarChart, RadialBar, PolarAngleAxis,
} from 'recharts'

const RISK_COLOR = { 'On Track': '#14b8a6', Moderate: '#8b5cf6', 'At Risk': '#f97316', 'Not started': '#cbd5e1' }
const RISK_STYLE = {
  'On Track': 'bg-teal-50 text-teal-600',
  Moderate: 'bg-purple-50 text-purple-600',
  'At Risk': 'bg-highlight-50 text-highlight-600',
  'Not started': 'bg-navy-50 text-navy-400',
}
// A topic with no quiz attempts has no evidence yet, so it is shown as 'Not started', not as a risk.
const outlook = (t) => (t.attempts === 0 ? 'Not started' : t.risk_level)
const TREND = { improving: '📈 Improving', steady: '➖ Steady', declining: '📉 Declining' }

export function RiskPill({ level }) {
  return <span className={`pill ${RISK_STYLE[level] || 'bg-navy-50 text-navy-600'}`}>{level}</span>
}

function Gauge({ value, level }) {
  const color = RISK_COLOR[level] || '#14b8a6'
  return (
    <div className="relative h-44">
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart
          data={[{ value, fill: color }]} innerRadius="78%" outerRadius="100%"
          startAngle={225} endAngle={-45} barSize={13}
        >
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} angleAxisId={0} />
          <RadialBar dataKey="value" cornerRadius={8} background={{ fill: '#e8edf7' }} angleAxisId={0} />
        </RadialBarChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
        <span className="text-3xl font-bold text-navy-700 leading-none">{Math.round(value)}%</span>
        <span className="text-[10px] text-navy-400 mt-1.5 text-center leading-tight">predicted<br />next quiz</span>
      </div>
    </div>
  )
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="bg-white rounded-xl shadow-lg border border-navy-50 px-3 py-2 text-xs">
      <p className="font-semibold text-navy-700 mb-1">{label}</p>
      <p className="text-navy-500">Current average: <b>{row.Current != null ? `${Math.round(row.Current)}%` : 'no quiz yet'}</b></p>
      <p className="text-navy-500">Predicted next: <b style={{ color: RISK_COLOR[row.risk] }}>{Math.round(row.Predicted)}%</b></p>
      <p className="text-navy-400 mt-1">{row.risk} · {row.confidence} confidence</p>
    </div>
  )
}

/** "Performance Prediction" section (Progress page). `data` = GET /api/prediction */
export default function PredictionPanel({ data }) {
  const navigate = useNavigate()
  if (!data) return null
  const m = data.model
  const topics = data.topics
  const counts = { 'At Risk': 0, Moderate: 0, 'On Track': 0, 'Not started': 0 }
  topics.forEach((t) => { counts[outlook(t)] += 1 })

  // horizontal bars: long topic names read fine on the Y axis and the chart grows with the number of topics
  const chart = [...topics]
    .sort((a, b) => (b.attempts > 0) - (a.attempts > 0) || b.predicted_score - a.predicted_score)
    .map((t) => ({ topic: t.topic, Current: t.current_avg, Predicted: t.predicted_score, risk: outlook(t), confidence: t.confidence }))
  const focus = topics.filter((t) => t.attempts > 0 && t.risk_level !== 'On Track').slice(0, 3)

  return (
    <section className="card mb-6">
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div>
          <h2 className="text-lg font-semibold text-navy-700">Performance Prediction</h2>
          <p className="text-xs text-navy-400 mt-0.5">
            Predicted score on your next quiz in each topic, from your quiz history, lesson videos watched and study time.
          </p>
        </div>
        <span className="pill bg-navy-50 text-navy-600" title={m.note}>🤖 {m.name} · MAE {m.mae} · R² {m.r2}</span>
      </div>

      {topics.length === 0 ? (
        <p className="text-sm text-navy-400">Enroll in a course and attempt a quiz to get predictions.</p>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            <div className="rounded-2xl bg-navy-50/60 p-3">
              <Gauge value={data.overall_predicted_score} level={data.risk_level} />
              <div className="flex justify-center gap-2 -mt-1 pb-1">
                <RiskPill level={data.risk_level} />
                <span className="pill bg-white text-navy-600">{TREND[data.trend] || data.trend}</span>
              </div>
            </div>

            <div className="rounded-2xl bg-navy-50/60 p-5 flex flex-col justify-center gap-3">
              <p className="text-xs text-navy-400 font-medium">Topics by outlook</p>
              {['At Risk', 'Moderate', 'On Track', 'Not started'].map((lvl) => (
                <div key={lvl}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-navy-600">{lvl}</span>
                    <span className="font-semibold text-navy-700">{counts[lvl]}</span>
                  </div>
                  <div className="h-2 bg-white rounded-full overflow-hidden">
                    <div className="h-full rounded-full" style={{ width: `${(counts[lvl] / topics.length) * 100}%`, background: RISK_COLOR[lvl] }} />
                  </div>
                </div>
              ))}
            </div>

            <div className="rounded-2xl bg-navy-50/60 p-5">
              <p className="text-xs text-navy-400 font-medium mb-3">🎯 Focus next</p>
              {focus.length === 0 ? (
                <p className="text-sm text-navy-500">No attempted topic is at risk. Take quizzes in new topics to extend your predictions.</p>
              ) : (
                <div className="space-y-2.5">
                  {focus.map((t) => (
                    <button
                      key={t.topic}
                      disabled={!t.lesson_id}
                      onClick={() => navigate(`/courses/${t.course_id}?lesson=${t.lesson_id}`)}
                      className="w-full text-left bg-white rounded-xl px-3 py-2 hover:shadow-md transition-shadow disabled:cursor-default"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-navy-700 truncate">{t.topic}</span>
                        <span className="text-xs font-bold" style={{ color: RISK_COLOR[t.risk_level] }}>{Math.round(t.predicted_score)}%</span>
                      </div>
                      {t.lesson_title && <span className="text-[11px] text-navy-400">Open: {t.lesson_title} →</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <ResponsiveContainer width="100%" height={Math.max(260, chart.length * 40 + 70)}>
            <BarChart data={chart} layout="vertical" margin={{ top: 30, right: 24, left: 8, bottom: 8 }} barGap={2} barCategoryGap="22%">
              <CartesianGrid strokeDasharray="3 3" stroke="#eef2f9" horizontal={false} />
              <XAxis type="number" domain={[0, 100]} ticks={[0, 25, 50, 60, 80, 100]} tick={{ fontSize: 11, fill: '#3a5a92' }} />
              <YAxis type="category" dataKey="topic" width={125} tick={{ fontSize: 12, fill: '#1f3a6e' }} axisLine={false} tickLine={false} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgba(20,184,166,0.06)' }} />
              <ReferenceLine x={60} stroke="#f97316" strokeDasharray="4 4" label={{ value: 'At risk < 60', position: 'top', fontSize: 10, fill: '#f97316' }} />
              <ReferenceLine x={80} stroke="#14b8a6" strokeDasharray="4 4" label={{ value: 'On track ≥ 80', position: 'top', fontSize: 10, fill: '#14b8a6' }} />
              <Bar dataKey="Current" fill="#b8c4de" radius={[0, 4, 4, 0]} barSize={11} />
              <Bar dataKey="Predicted" radius={[0, 4, 4, 0]} barSize={11}>
                {chart.map((c) => <Cell key={c.topic} fill={RISK_COLOR[c.risk]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <div className="flex justify-center gap-5 text-xs text-navy-500 mt-1">
            <span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm" style={{ background: '#b8c4de' }} /> Current average</span>
            <span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm" style={{ background: '#14b8a6' }} /> Predicted (colour = outlook, grey = not started)</span>
          </div>

          <div className="overflow-x-auto mt-5">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-navy-400 border-b border-navy-50">
                  <th className="py-2 font-medium">Topic</th>
                  <th className="py-2 font-medium">Current avg</th>
                  <th className="py-2 font-medium">Predicted next</th>
                  <th className="py-2 font-medium">Outlook</th>
                  <th className="py-2 font-medium">Video watched</th>
                  <th className="py-2 font-medium">Confidence</th>
                </tr>
              </thead>
              <tbody>
                {topics.map((t) => (
                  <tr key={t.topic} className="border-b border-navy-50/60">
                    <td className="py-2.5 font-medium text-navy-700">{t.topic}</td>
                    <td className="py-2.5 text-navy-700">{t.current_avg != null ? `${Math.round(t.current_avg)}%` : '—'}</td>
                    <td className="py-2.5 font-semibold text-navy-700">{Math.round(t.predicted_score)}%</td>
                    <td className="py-2.5"><RiskPill level={outlook(t)} /></td>
                    <td className="py-2.5 text-navy-400">{Math.round(t.video_watched_percent)}%</td>
                    <td className="py-2.5 text-navy-400">{t.confidence} ({t.attempts} attempt{t.attempts === 1 ? '' : 's'})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-navy-400 mt-3">{m.note}</p>
        </>
      )}
    </section>
  )
}
