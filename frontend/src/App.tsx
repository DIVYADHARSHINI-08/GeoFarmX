import SetupPage from "./SetupPage";

import {
  DesignSystemPage,
} from "./pages/DesignSystemPage";


function App() {

  const showDesignSystem =
    import.meta.env.DEV
    && new URLSearchParams(
      window.location.search
    ).get("preview") === "design-system";

  if (showDesignSystem) {

    return <DesignSystemPage />;
  }

  return <SetupPage />;
}


export default App;