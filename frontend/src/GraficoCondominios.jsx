import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  Legend, ResponsiveContainer
} from 'recharts'

// Carrega Recharts apenas na aba de Analise & Rateio, sem penalizar login e compras.
export default function GraficoCondominios({ dados, formatarValor }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart layout="vertical" data={dados} margin={{ top: 8, right: 12, left: 3, bottom: 6 }} barCategoryGap="25%">
        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e3eaf4" />
        <XAxis type="number" tickFormatter={v => `R$ ${v >= 1000000 ? `${(v / 1000000).toFixed(1)}mi` : v >= 1000 ? `${Math.round(v / 1000)}mil` : v}`} fontSize={10} tickLine={false} axisLine={false} stroke="#8190a2" />
        <YAxis type="category" dataKey="name" width={112} tick={{ fontSize: 10, fill: '#50647e' }} tickFormatter={nome => String(nome).length > 19 ? `${String(nome).slice(0, 18)}…` : nome} tickLine={false} axisLine={false} />
        <RechartsTooltip formatter={valor => formatarValor(valor)} cursor={{ fill: '#f4f7fc' }} />
        <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '9px' }} />
        <Bar name="Solicitado" dataKey="Solicitado" fill="#9aacc7" radius={[0, 4, 4, 0]} isAnimationActive={false} />
        <Bar name="Aprovado" dataKey="Aprovado" fill="#356ae6" radius={[0, 4, 4, 0]} isAnimationActive={false} />
        <Bar name="Realizado" dataKey="Realizado" fill="#059669" radius={[0, 4, 4, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}
