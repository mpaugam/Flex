import { AuthProvider, useAuth } from "./auth";
import AddEntry from "./components/AddEntry";
import AuthScreen from "./components/AuthScreen";
import Header from "./components/Header";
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
      {path === "/add" ? <AddEntry /> : <Viewer />}
    </>
  );
}
