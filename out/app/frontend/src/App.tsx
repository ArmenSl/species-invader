import React from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { TableProvider } from "./contexts/TableContext";
import WhereTheDataComesFrom from "./pages/WhereTheDataComesFrom";
import WhereSpeciesWereRecorded from "./pages/WhereSpeciesWereRecorded";
import SpeciesInvaderWhatItIsAndHowToUseIt from "./pages/SpeciesInvaderWhatItIsAndHowToUseIt";
import SpeciesInvader from "./pages/SpeciesInvader";
import WhatHasBeenRecordedAndWhatIsAtRisk from "./pages/WhatHasBeenRecordedAndWhatIsAtRisk";

function App() {
  return (
    <TableProvider>
      <div className="app-container">
        <main className="app-main">
          <Routes>
            <Route path="/about" element={<WhereTheDataComesFrom />} />
            <Route path="/explore" element={<WhereSpeciesWereRecorded />} />
            <Route path="/" element={<SpeciesInvaderWhatItIsAndHowToUseIt />} />
            <Route path="/introduce" element={<SpeciesInvader />} />
            <Route path="/notebook" element={<WhatHasBeenRecordedAndWhatIsAtRisk />} />
            <Route path="/" element={<Navigate to="/" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </TableProvider>
  );
}
export default App;
