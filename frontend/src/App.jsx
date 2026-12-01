import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ToastProvider } from "./components/Toast";
import Gate from "./components/Gate";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Assistant from "./pages/Assistant";
import QuestionBank from "./pages/QuestionBank";
import Documents from "./pages/Documents";
import Quizzes from "./pages/Quizzes";
import QuizPlayer from "./pages/QuizPlayer";
import AttemptView from "./pages/AttemptView";
import Flashcards from "./pages/Flashcards";
import HistoryPage from "./pages/HistoryPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <BrowserRouter>
      <Gate>
        <ToastProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Dashboard />} />
              <Route path="assistant" element={<Assistant />} />
              <Route path="question-bank" element={<QuestionBank />} />
              <Route path="documents" element={<Documents />} />
              <Route path="quizzes" element={<Quizzes />} />
              <Route path="quizzes/:id" element={<QuizPlayer />} />
              <Route path="attempts/:id" element={<AttemptView />} />
              <Route path="flashcards" element={<Flashcards />} />
              <Route path="history" element={<HistoryPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </ToastProvider>
      </Gate>
    </BrowserRouter>
  );
}