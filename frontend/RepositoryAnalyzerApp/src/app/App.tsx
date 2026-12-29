import { Routes, Route, Outlet } from "react-router-dom";
import Welcome from "../pages/welcome";
import ChatPage from "../pages/chat";
import "../App.css";
import { Loading } from "../pages/loading";

function Shell() {
  return (
    <main className="container">
      <Outlet />
    </main>
  );
}

function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route path="/" element={<Welcome />} />
        <Route path="/loading" element={<Loading />} />
        <Route path="/chat" element={<ChatPage />} />
      </Route>
    </Routes>
  );
}

export default App;
