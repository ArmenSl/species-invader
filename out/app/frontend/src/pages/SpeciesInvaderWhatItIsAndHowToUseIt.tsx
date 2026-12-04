import React from "react";
import { useNavigate } from "react-router-dom";
import { AgentComponent } from "../components/AgentComponent";

const SpeciesInvaderWhatItIsAndHowToUseIt: React.FC = () => {
  const navigate = useNavigate();
  return (
    <div id="Home">
    <nav id="home_menu">
      <ul style={{"listStyle": "none", "padding": 0, "margin": 0}}>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/"); }}>{"Home"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/introduce" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/introduce"); }}>{"Introduce a species"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/explore" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/explore"); }}>{"Explorer"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/notebook" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/notebook"); }}>{"Notebook"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/about" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/about"); }}>{"About"}</a></li>
      </ul>
    </nav>
    <iframe id="home_page" src="http://localhost:8000/explorer/home.html?embed=1" title="What Species Invader does, how it works, its three screens and the data behind it" />
    <AgentComponent id="assistant_panel" agent-name="species_assistant" agent-title="Ask the data" />    </div>
  );
};

export default SpeciesInvaderWhatItIsAndHowToUseIt;
