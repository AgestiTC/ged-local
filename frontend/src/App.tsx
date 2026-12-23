import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import MainLayout from './components/layout/MainLayout'
import ReportsPage from './pages/ReportsPage'
import ErrorBoundary from './components/common/ErrorBoundary'
import LoadingSpinner from './components/common/LoadingSpinner'
import AuthGate from './components/auth/AuthGate'

const GEDPage = lazy(() => import('./pages/GEDPage'))
const DuplicatesPage = lazy(() => import('./pages/DuplicatesPage'))
const RangementPage = lazy(() => import('./pages/RangementPage'))
const ClesAccesPage = lazy(() => import('./pages/ClesAccesPage'))
const ApparencePage = lazy(() => import('./pages/ApparencePage'))
const ScansPage = lazy(() => import('./pages/ScansPage'))
const RemarkablePage = lazy(() => import('./pages/RemarkablePage'))
const PlaudPage = lazy(() => import('./pages/PlaudPage'))
const TelechargementsPage = lazy(() => import('./pages/TelechargementsPage'))
const MailsPage = lazy(() => import('./pages/MailsPage'))
const MesBoitesPage = lazy(() => import('./pages/MesBoitesPage'))
const ContactsPage = lazy(() => import('./pages/ContactsPage'))
const AgendaPage = lazy(() => import('./pages/AgendaPage'))
const TachesPage = lazy(() => import('./pages/TachesPage'))
const DocApplicationsPage = lazy(() => import('./pages/DocApplicationsPage'))
const LinksPage = lazy(() => import('./pages/LinksPage'))
const RegroupementsPage = lazy(() => import('./pages/RegroupementsPage'))
const DossiersPage = lazy(() => import('./pages/DossiersPage'))
const DossierDetailPage = lazy(() => import('./pages/DossierDetailPage'))
const AideDossiersPage = lazy(() => import('./pages/AideDossiersPage'))
const IAInternetPage = lazy(() => import('./pages/IAInternetPage'))
const WikiPage = lazy(() => import('./pages/WikiPage'))
const WikiBooksPage = lazy(() => import('./pages/WikiBooksPage'))
const WikiBookReader = lazy(() => import('./pages/WikiBookReader'))
const WikiPropositions = lazy(() => import('./pages/WikiPropositions'))
const HuggingFacePage = lazy(() => import('./pages/HuggingFacePage'))
const AdminPage = lazy(() => import('./pages/AdminPage'))
const LogsPage = lazy(() => import('./pages/LogsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const PresentationViewer = lazy(() => import('./pages/PresentationViewer'))

function PageLoader() {
  return (
    <div className="flex items-center justify-center h-full py-20">
      <LoadingSpinner label="Chargement…" />
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      {/* Authentification (SSO) : éteinte = l'application s'affiche telle quelle ; voir AuthGate. */}
      <AuthGate>
      <Routes>
        {/* Visionneuse plein écran — hors layout (nouvel onglet) */}
        <Route path="presentation/:id" element={
          <Suspense fallback={<PageLoader />}>
            <PresentationViewer />
          </Suspense>
        } />
        <Route element={<MainLayout />}>
          <Route index element={<ErrorBoundary><ReportsPage /></ErrorBoundary>} />
          <Route path="ged" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <GEDPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="doc-applications" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <DocApplicationsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="agenda" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <AgendaPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="taches" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <TachesPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="contacts" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <ContactsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="mails" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <MailsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* Mes boîtes : ouvert à tous (Paramètres est réservé aux administrateurs) — 29/11/2026. */}
          <Route path="mails/boites" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <MesBoitesPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* Mes clés d'accès : ouvert à tous, depuis le menu utilisateur (Paramètres est réservé aux administrateurs). */}
          <Route path="cles-acces" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <ClesAccesPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* Apparence (barre ou menu, thème des saisons) : ouvert à tous, depuis le menu du compte. */}
          <Route path="apparence" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <ApparencePage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="scans" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <ScansPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="remarkable" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <RemarkablePage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="plaud" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <PlaudPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="telechargements" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <TelechargementsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* Même page, ouverte sur lycostorrent (menu Téléchargements › Chercher un média). */}
          <Route path="medias" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <TelechargementsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="doublons" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <DuplicatesPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="rangement" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <RangementPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="liens" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <LinksPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* « Réorganiser » est fusionné dans Rangement › Plan de classement (décision D9, 13/11/2026). */}
          <Route path="reorganiser" element={<Navigate to="/rangement" replace />} />
          <Route path="regroupements" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <RegroupementsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="dossiers" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <DossiersPage />
              </Suspense>
            </ErrorBoundary>
          } />
          {/* « aide » / « ia-internet » AVANT « :slug » sinon capturées comme des slugs de dossier. */}
          <Route path="dossiers/ia-internet" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <IAInternetPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="dossiers/aide" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <AideDossiersPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="dossiers/:slug" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <DossierDetailPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="wiki" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <WikiPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="wiki/livres" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <WikiBooksPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="wiki/propositions" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <WikiPropositions />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="wiki/livres/:id" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <WikiBookReader />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="huggingface" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <HuggingFacePage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="admin" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <AdminPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="logs" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <LogsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="settings" element={
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <SettingsPage />
              </Suspense>
            </ErrorBoundary>
          } />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      </AuthGate>
    </BrowserRouter>
  )
}
