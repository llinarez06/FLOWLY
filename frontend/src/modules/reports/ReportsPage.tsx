import { useSearchParams } from 'react-router-dom';
import { DashboardView } from './DashboardView';
import { ReportBuilder } from './ReportBuilder';

type Tab = 'estrategico' | 'operativo' | 'constructor';

const TABS: { key: Tab; label: string }[] = [
  { key: 'estrategico', label: 'Dashboard estratégico' },
  { key: 'operativo', label: 'Dashboard operativo' },
  { key: 'constructor', label: 'Constructor de reportes' },
];

export function ReportsPage() {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find((t) => t.key === params.get('vista'))?.key ?? 'estrategico') as Tab;

  return (
    <section>
      <header className="page-head">
        <div>
          <h2>Reportes y dashboards</h2>
          <p className="sub">
            {tab === 'constructor'
              ? 'Arme reportes con datos de expedientes, documentos, tareas o Pagos y tesorería; guárdelos y expórtelos a CSV, Excel o PDF.'
              : tab === 'estrategico'
                ? 'Visión de dirección: cobertura documental, aprobación, vencimientos y crecimiento.'
                : 'Visión del día a día: carga de trabajo, SLA y cuellos de botella de los procesos.'}
          </p>
        </div>
        <div className="segmented scroll" role="tablist" aria-label="Vista">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              className={tab === t.key ? 'on' : ''}
              onClick={() => setParams({ vista: t.key })}
            >
              {t.label}
            </button>
          ))}
        </div>
      </header>
      {tab === 'constructor' ? <ReportBuilder /> : <DashboardView key={tab} mode={tab} />}
    </section>
  );
}
