import { Link } from "react-router-dom";
import { useApp } from "../context/AppContext";

export function NotFoundPage() {
  const { t } = useApp();
  return (
    <div className="card" style={{ maxWidth: 520, margin: "20px auto", textAlign: "center" }}>
      <h1>404 · {t.notFound.title}</h1>
      <p className="muted">{t.notFound.body}</p>
      <Link to="/" className="btn btn-primary">
        {t.notFound.goHome}
      </Link>
    </div>
  );
}
