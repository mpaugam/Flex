import { AuthProvider, useAuth } from "./auth";
import AddEntry from "./components/AddEntry";
import AdminPage from "./components/AdminPage";
import AuthScreen from "./components/AuthScreen";
import ComparePage from "./components/ComparePage";
import Header from "./components/Header";
import PublicSharePage from "./components/PublicSharePage";
import ImportPage from "./components/ImportPage";
import ReviewPage from "./components/ReviewPage";
import SettingsPage from "./components/SettingsPage";
import Viewer from "./components/Viewer";
import { usePath } from "./router";

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}

function Shell() {
  const { user, loading } = useAuth();
  const path = usePath();
  // Share links are public: no account, no header.
  if (path.startsWith("/s/")) return <PublicSharePage token={path.slice(3)} />;
  if (loading) return null;
  // A password reset link works signed in or not.
  if (path === "/reset") return <AuthScreen />;
  if (!user) return <AuthScreen />;
  return (
    <>
      <Header />
      {path === "/add" ? (
        <AddEntry />
      ) : path === "/compare" ? (
        <ComparePage />
      ) : path === "/import" ? (
        <ImportPage />
      ) : path === "/admin" ? (
        <AdminPage />
      ) : path === "/settings" ? (
        <SettingsPage />
      ) : path === "/review" ? (
        <ReviewPage />
      ) : (
        <Viewer />
      )}
    </>
  );
}
