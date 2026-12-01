import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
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

export const App: React.FC = () => {
  return (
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
  );
};
