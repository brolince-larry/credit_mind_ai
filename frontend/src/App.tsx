import { useEffect, useMemo, useState } from "react";
import { createApi, type Application, type AssessmentRecord, type Choice, type Summary, type User } from "./api";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentView from "./components/AssessmentView";
import RecentList from "./components/RecentList";
import SignIn from "./components/SignIn";

type Screen =
  | { name: "new" }
  | { name: "recent"; rows: Summary[] }
  | { name: "record"; record: AssessmentRecord };

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [screen, setScreen] = useState<Screen>({ name: "new" });
  const [error, setError] = useState("");

  // forget everything on screen, so the next person at this computer sees none of it
  const clear = () => {
    setUser(null);
    setScreen({ name: "new" });
    setError("");
  };
  const api = useMemo(() => createApi(clear), []);
  const officer = user?.role === "officer";

  useEffect(() => {
    api.session().then(setUser, () => {}); // still signed in after a page reload
  }, [api]);

  async function signOut() {
    try {
      await api.signOut();
      clear();
    } catch (problem) {
      setError(`Still signed in: ${(problem as Error).message}`);
    }
  }

  async function show(load: () => Promise<Screen>) {
    setError("");
    try {
      setScreen(await load());
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const openRecord = async (id: string): Promise<Screen> => ({ name: "record", record: await api.read(id) });
  const openRecent = () => show(async () => ({ name: "recent", rows: await api.recent() }));

  async function assess(application: Application) {
    const { assessment_id } = await api.assess(application);
    setScreen(await openRecord(assessment_id));
  }

  async function decide(id: string, choice: Choice, reason: string) {
    await api.decide(id, choice, reason);
    setScreen(await openRecord(id));
  }

  return (
    <>
      <header>
        <h1>CreditMind AI</h1>
        {user && (
          <nav>
            <span className="hint">{user.username} ({user.role})</span>
            {officer && <button onClick={() => show(async () => ({ name: "new" }))}>New assessment</button>}
            <button onClick={openRecent}>Recent</button>
            <button onClick={signOut}>Sign out</button>
          </nav>
        )}
      </header>
      <main>
        <p className="banner">Decision support for trained staff. The system does not approve or reject loans.</p>
        {error && <p role="alert" className="error">{error}</p>}
        {!user ? (
          <SignIn api={api} onSignedIn={setUser} />
        ) : screen.name === "recent" ? (
          <RecentList rows={screen.rows} onOpen={(id) => show(() => openRecord(id))} />
        ) : screen.name === "record" ? (
          <AssessmentView
            key={screen.record.id}
            record={screen.record}
            onDecide={officer ? (choice, reason) => decide(screen.record.id, choice, reason) : undefined}
          />
        ) : officer ? (
          <ApplicationForm onSubmit={assess} />
        ) : (
          <p className="card">Your role is read-only. Open “Recent” to review assessments.</p>
        )}
      </main>
    </>
  );
}
