import { useState } from "react";
import type { Api, Application, AssessmentRecord, Choice, Summary } from "./api";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentView from "./components/AssessmentView";
import RecentList from "./components/RecentList";
import SignIn from "./components/SignIn";

type Screen =
  | { name: "new" }
  | { name: "recent"; rows: Summary[] }
  | { name: "record"; record: AssessmentRecord };

export default function App() {
  const [api, setApi] = useState<Api | null>(null);
  const [screen, setScreen] = useState<Screen>({ name: "new" });
  const [error, setError] = useState("");

  async function show(load: () => Promise<Screen>) {
    setError("");
    try {
      setScreen(await load());
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const openRecord = async (id: string): Promise<Screen> => ({ name: "record", record: await api!.read(id) });

  async function assess(application: Application) {
    const { assessment_id } = await api!.assess(application);
    setScreen(await openRecord(assessment_id));
  }

  async function decide(id: string, choice: Choice, reason: string) {
    await api!.decide(id, choice, reason);
    setScreen(await openRecord(id));
  }

  return (
    <>
      <header>
        <h1>CreditMind AI</h1>
        {api && (
          <nav>
            <button onClick={() => show(async () => ({ name: "new" }))}>New assessment</button>
            <button onClick={() => show(async () => ({ name: "recent", rows: await api.recent() }))}>Recent</button>
            <button onClick={() => { setApi(null); setScreen({ name: "new" }); }}>Sign out</button>
          </nav>
        )}
      </header>
      <main>
        <p className="banner">Decision support for trained staff. The system does not approve or reject loans.</p>
        {error && <p role="alert" className="error">{error}</p>}
        {!api ? (
          <SignIn onSignedIn={(signedIn) => setApi(signedIn)} />
        ) : screen.name === "new" ? (
          <ApplicationForm onSubmit={assess} />
        ) : screen.name === "recent" ? (
          <RecentList rows={screen.rows} onOpen={(id) => show(() => openRecord(id))} />
        ) : (
          <AssessmentView
            key={screen.record.id}
            record={screen.record}
            onDecide={(choice, reason) => decide(screen.record.id, choice, reason)}
          />
        )}
      </main>
    </>
  );
}
