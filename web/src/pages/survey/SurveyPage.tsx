import { useQuery } from '@tanstack/react-query';
import { api, type ApiError } from '../../api/client';
import { trendLabel } from '../../utils/trend';

export function SurveyPage() {
  const { data, error, isPending } = useQuery({
    queryKey: ['survey'],
    queryFn: api.getSurvey,
    retry: false,
  });

  return (
    <section className="parch-card">
      <h1 className="page-title">多数据集滚动评测</h1>
      {isPending && <p role="status">正在读取横向报告…</p>}
      {error && ((error as ApiError).code === 'survey_not_found' ? (
        <p role="status">尚未生成报告。请在仓库根目录运行 <code>rlab survey --out reports/survey</code>，然后刷新此页。</p>
      ) : <p role="alert">{error.message}</p>)}
      {data && (
        <>
          <p>生成时间（UTC） <time dateTime={data.generated_at_utc}>{data.generated_at_utc}</time></p>
          <p>模型 {data.models.join('、')}。起点 {data.start_rule}。每 {data.refit_every} 步计划重拟合。</p>
          <p>{data.note} 同一数据集按可比层 MAE 比较，比最小 MAE 高不超过 0.1% 的模型并列首位。</p>
          <p>未纳入模型及原因</p>
          <ul>{data.omitted.map(({ model, reason }) => <li key={model}>{model}：{reason}</li>)}</ul>
          <div className="table-wrap">
            <table className="academic-table">
              <thead>
                <tr>
                  {[
                    '数据集', '观测数', '单位', '全数据趋势', '初始训练段首选', '滚动起点',
                    '可比点数', 'MAE 首位', '共同点 MAE', '模型状态与覆盖率', '说明',
                  ].map((label) => <th key={label} scope="col">{label}</th>)}
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <tr key={row.dataset}>
                    <th scope="row">{row.dataset}</th>
                    <td>{row.n}</td>
                    <td>{row.unit}</td>
                    <td>{trendLabel(row.trend)}</td>
                    <td>{row.primary.join('、') || '—'}</td>
                    <td>{row.start ?? '—'}</td>
                    <td>{row.comparable_n}</td>
                    <td>{row.best_model ?? '—'}</td>
                    <td>{row.best_mae ?? '—'}</td>
                    <td>
                      <details>
                        <summary>查看统计</summary>
                        <p>拟合状态（重拟合次数）</p>
                        {Object.entries(row.fit_statuses).map(([model, statuses]) => (
                          <div key={model}>{model} · {statusCounts(statuses)}</div>
                        ))}
                        <p>逐点预测状态</p>
                        {Object.entries(row.prediction_statuses).map(([model, statuses]) => (
                          <div key={model}>{model} · {statusCounts(statuses)}</div>
                        ))}
                        <p>因覆盖率低被排除的模型</p>
                        {Object.entries(row.excluded_coverage).map(([model, coverage]) => (
                          <div key={model}>{model} · {coverage.toLocaleString('zh-CN', { style: 'percent', maximumFractionDigits: 2 })}</div>
                        ))}
                        {Object.keys(row.excluded_coverage).length === 0 && '无'}
                      </details>
                    </td>
                    <td>{row.warning || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function statusCounts(statuses: Record<string, number>) {
  return Object.entries(statuses).map(([status, count]) => status + " " + count).join('、') || '—';
}
