import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import QuizResult from "../components/QuizResult";
import { ErrorBanner, Skeleton } from "../components/ui";

export default function AttemptView() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get(`/attempts/${id}`)
      .then(setResult)
      .catch((e) => setError(e.message));
  }, [id]);

  if (error)
    return (
      <div className="space-y-4">
        <ErrorBanner message={error} />
        <Link to="/quizzes" className="btn-secondary">
          Back to quizzes
        </Link>
      </div>
    );
  if (!result) return <Skeleton className="h-96" />;
  return <QuizResult result={result} onRetake={() => navigate(`/quizzes/${result.quiz_id}`)} />;
}