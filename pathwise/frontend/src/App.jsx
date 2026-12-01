import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import Login from './pages/Login'
import Signup from './pages/Signup'

// Pages are loaded on demand, so the first screen downloads much less JavaScript
// (the chart library is only fetched when a page that draws charts is opened).
const Dashboard = lazy(() => import('./pages/Dashboard'))
const MyLearning = lazy(() => import('./pages/MyLearning'))
const Courses = lazy(() => import('./pages/Courses'))
const CourseDetail = lazy(() => import('./pages/CourseDetail'))
const Recommendations = lazy(() => import('./pages/Recommendations'))
const Progress = lazy(() => import('./pages/Progress'))
const Assessments = lazy(() => import('./pages/Assessments'))
const QuizTake = lazy(() => import('./pages/QuizTake'))

function PageLoader() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-navy-50/40">
      <div className="h-9 w-9 rounded-full border-4 border-navy-100 border-t-teal-500 animate-spin" />
    </div>
  )
}

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />

        <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
        <Route path="/my-learning" element={<ProtectedRoute><MyLearning /></ProtectedRoute>} />
        <Route path="/courses" element={<ProtectedRoute><Courses /></ProtectedRoute>} />
        <Route path="/courses/:courseId" element={<ProtectedRoute><CourseDetail /></ProtectedRoute>} />
        <Route path="/recommendations" element={<ProtectedRoute><Recommendations /></ProtectedRoute>} />
        <Route path="/progress" element={<ProtectedRoute><Progress /></ProtectedRoute>} />
        <Route path="/assessments" element={<ProtectedRoute><Assessments /></ProtectedRoute>} />
        <Route path="/assessments/:quizId" element={<ProtectedRoute><QuizTake /></ProtectedRoute>} />

        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  )
}
