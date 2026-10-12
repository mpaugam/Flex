import { AuthProvider, useAuth } from "./auth";
import AddEntry from "./components/AddEntry";
import AuthScreen from "./components/AuthScreen";
import ComparePage from "./components/ComparePage";
import Header from "./components/Header";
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
  if (loading) return null;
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
