import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Chat from "./pages/Chat";
import CreateListing from "./pages/CreateListing";
import Dashboard from "./pages/Dashboard";
import Demand from "./pages/Demand";
import Discover from "./pages/Discover";
import Enquiries from "./pages/Enquiries";
import Fusion from "./pages/Fusion";
import Inventory from "./pages/Inventory";
import ListingDetail from "./pages/ListingDetail";
import MyResources from "./pages/MyResources";
import NegotiationPage from "./pages/Negotiation";

export default function App() {
  return (
    <Routes>
      <Route index element={<Chat />} />
      <Route element={<Layout />}>
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="discover" element={<Discover />} />
        <Route path="create" element={<CreateListing />} />
        <Route path="listing/:id" element={<ListingDetail />} />
        <Route path="inventory" element={<Inventory />} />
        <Route path="negotiation" element={<NegotiationPage />} />
        <Route path="demand" element={<Demand />} />
        <Route path="fusion" element={<Fusion />} />
        <Route path="resources" element={<MyResources />} />
        <Route path="enquiries" element={<Enquiries />} />
        <Route path="*" element={<div className="py-20 text-center text-slate-500">Page not found</div>} />
      </Route>
    </Routes>
  );
}
