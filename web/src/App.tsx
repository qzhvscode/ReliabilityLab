import React, { useEffect, useState } from 'react';
import { Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AppLayout } from './components/layout/AppLayout';
import { DatasetListPage } from './pages/datasets/DatasetListPage';
import { DatasetDetailPage } from './pages/datasets/DatasetDetailPage';
import { ModelingPage } from './pages/modeling/ModelingPage';
import { ExperimentListPage } from './pages/experiments/ExperimentListPage';
import { ExperimentDetailPage } from './pages/experiments/ExperimentDetailPage';
import { ComparePage } from './pages/compare/ComparePage';
import { DiagnosePage } from './pages/diagnose/DiagnosePage';
import { ConclusionPage } from './pages/conclusion/ConclusionPage';
import { CustomModelPage } from './pages/custom/CustomModelPage';
import { AuditPage } from './pages/audit/AuditPage';
import { SurveyPage } from './pages/survey/SurveyPage';
import { SimulationPage } from './pages/simulation/SimulationPage';
import { QuestionsPage } from './pages/questions/QuestionsPage';
import { WorkbenchTransitionSplash } from './components/splash/WorkbenchTransitionSplash';

/** 介绍页的“进入工作台”会带上 from=intro：播一次过渡动画，并从地址里去掉这个参数，刷新不会重播 */
function useIntroEntry(): [boolean, () => void] {
  const location = useLocation();
  const navigate = useNavigate();
  const [entering, setEntering] = useState(() => new URLSearchParams(location.search).get('from') === 'intro');
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    if (params.get('from') !== 'intro') return;
    params.delete('from');
    const search = params.toString();
    navigate({ pathname: location.pathname, search: search ? `?${search}` : '', hash: location.hash }, { replace: true });
  }, [location, navigate]);
  return [entering, () => setEntering(false)];
}

export const App: React.FC = () => {
  const [entering, finishEntering] = useIntroEntry();
  return (
    <>
      {entering && <WorkbenchTransitionSplash onFinish={finishEntering} />}
      <Routes>
        <Route path="/" element={<AppLayout />}>
          <Route index element={<Navigate to="/datasets" replace />} />
          <Route path="custom" element={<CustomModelPage />} />
          <Route path="survey" element={<SurveyPage />} />
          <Route path="simulation" element={<SimulationPage />} />
          <Route path="audit" element={<AuditPage />} />
          <Route path="questions" element={<QuestionsPage />} />
          <Route path="datasets" element={<DatasetListPage />} />
          <Route path="datasets/:name" element={<DatasetDetailPage />} />
          <Route path="modeling" element={<ModelingPage />} />
          <Route path="experiments" element={<ExperimentListPage />} />
          <Route path="experiments/:id" element={<ExperimentDetailPage />} />
          <Route path="experiments/:id/compare" element={<ComparePage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="diagnose" element={<DiagnosePage />} />
          <Route path="conclusion" element={<ConclusionPage />} />
          <Route path="*" element={<Navigate to="/datasets" replace />} />
        </Route>
      </Routes>
    </>
  );
};
