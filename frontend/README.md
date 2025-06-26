# SCORMScopeAI  Search Interface - Frontend

## Summary

This frontend application provides an intuitive, AI-powered search interface for SCORM training content. Built with Next.js 15 and React, it enables HR employees and training managers to quickly find relevant training materials using natural language queries. The interface connects to the backend SCORM processing pipeline to deliver instant, contextual search results across hundreds of training modules.

## Value Proposition

- **Natural Language Search**: Users can search using everyday language without complex query syntax
- **Instant Results**: Real-time search results with AI-enhanced relevance ranking
- **Source Attribution**: Every result includes clear citations to original training materials
- **Modern UI/UX**: Clean, responsive interface built with Tailwind CSS and shadcn/ui components
- **Accessibility**: WCAG compliant design ensures usability for all employees

## Technology Stack

- **Framework**: Next.js 15.2.4 with App Router
- **Language**: TypeScript
- **Styling**: Tailwind CSS with custom design system
- **UI Components**: shadcn/ui for consistent, accessible components
- **State Management**: React hooks and context
- **API Communication**: Native fetch with custom hooks
- **Package Manager**: pnpm for efficient dependency management

## Architecture Overview

```plaintext
User Query → Search Component → API Route → Backend Service → AI Search → Results Display
```

Key components:

1. **Search Interface** - Natural language input with real-time suggestions
2. **Results Display** - Formatted search results with source citations
3. **API Routes** - Next.js API routes for backend communication
4. **Custom Hooks** - Reusable logic for data fetching and state management
5. **UI Components** - Modular, accessible interface components

## Prerequisites

### Environment Setup

1. Create a `.env.local` file in the frontend directory:

```env
# Backend API Configuration
NEXT_PUBLIC_API_URL=http://localhost:8000

# Optional: Analytics or monitoring
NEXT_PUBLIC_ANALYTICS_ID=your_analytics_id
```

### Development Environment

```bash
# Install pnpm if not already installed
npm install -g pnpm

# Install dependencies
pnpm install

# Run development server
pnpm dev
```

## Project Structure

```text
frontend/
├── app/                      # Next.js App Router
│   ├── layout.tsx           # Root layout with providers
│   ├── page.tsx             # Home page with search interface
│   ├── globals.css          # Global styles
│   └── api/                 # API routes (if any)
├── components/              # React components
│   ├── ui/                  # shadcn/ui components
│   ├── search/              # Search-specific components
│   └── layout/              # Layout components
├── hooks/                   # Custom React hooks
├── lib/                     # Utility functions and helpers
│   ├── utils.ts            # Common utilities
│   └── api.ts              # API client functions
├── public/                  # Static assets
├── styles/                  # Additional styles
└── types/                   # TypeScript type definitions
```

## How to Use

### Development

1. Start the development server:

    ```bash
    pnpm dev
    ```

2. Open [http://localhost:3000](http://localhost:3000) in your browser

3. The application will hot-reload as you make changes

### Building for Production

```bash
# Build the application
pnpm build

# Run production build locally
pnpm start
```

### Testing

```bash
# Run unit tests
pnpm test

# Run tests in watch mode
pnpm test:watch

# Run e2e tests
pnpm test:e2e
```

## Features

### Search Interface

The main search interface provides:

- **Auto-complete**: Suggestions based on common training topics
- **Search History**: Recent searches for quick access
- **Filters**: Filter by content type (PDF, video, etc.)
- **Advanced Options**: Date ranges, specific modules, etc.

### Results Display

Search results include:

- **Title and Summary**: Clear heading with AI-generated summary
- **Source Information**: Original file name and module
- **Relevance Score**: Visual indicator of match quality
- **Quick Actions**: View, download, or share options

### Example Search Queries

- "safety procedures for chemical spills"
- "how to report workplace hazards"
- "emergency response training videos"
- "forklift operation best practices"

## API Integration

### Search Endpoint

The frontend communicates with the backend search API:

```typescript
// lib/api.ts
export async function searchSCORM(query: string) {
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/scorm`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ prompt: query }),
  });

  if (!response.ok) {
    throw new Error("Search failed");
  }

  return response.json();
}
```

### Custom Hooks

```typescript
// hooks/useSearch.ts
export function useSearch() {
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const search = async (query: string) => {
    setLoading(true);
    try {
      const data = await searchSCORM(query);
      setResults(data.results);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  return { search, results, loading, error };
}
```

## UI Components

The application uses shadcn/ui components for consistency:

- **Input**: Search input with debouncing
- **Button**: Primary actions and filters
- **Card**: Result display containers
- **Dialog**: Detailed view modals
- **Toast**: Notifications and errors
- **Skeleton**: Loading states

## Styling

Tailwind CSS configuration includes:

- Custom color palette matching SCORMScopeAI  branding
- Responsive breakpoints for mobile/tablet/desktop
- Dark mode support (if enabled)
- Custom animations for smooth interactions

## Performance Optimization

- **Code Splitting**: Automatic with Next.js App Router
- **Image Optimization**: Next.js Image component for responsive images
- **Font Optimization**: Next Font for optimal loading
- **Caching**: SWR or React Query for API response caching
- **Bundle Analysis**: Regular monitoring of JavaScript bundle size

## Accessibility

The interface follows WCAG 2.1 Level AA guidelines:

- Keyboard navigation support
- Screen reader announcements
- High contrast mode support
- Focus indicators
- ARIA labels and roles

## Deployment

### Vercel (Recommended)

```bash
# Install Vercel CLI
npm i -g vercel

# Deploy
vercel
```

### Docker

```dockerfile
FROM node:20-alpine AS base

# Install dependencies
FROM base AS deps
RUN apk add --no-cache libc6-compat
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN corepack enable pnpm && pnpm i --frozen-lockfile

# Build application
FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN corepack enable pnpm && pnpm build

# Production image
FROM base AS runner
WORKDIR /app
ENV NODE_ENV production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

EXPOSE 3000
CMD ["node", "server.js"]
```

## Monitoring

- **Error Tracking**: Sentry or similar for production errors
- **Analytics**: Track search patterns and user behavior
- **Performance**: Core Web Vitals monitoring
- **Uptime**: Health check endpoint at `/api/health`

## Contributing

### Development Guidelines

1. Follow the existing component patterns
2. Write TypeScript with proper types
3. Include unit tests for new features
4. Update documentation for API changes
5. Follow the ESLint and Prettier configurations

### Code Style

- Use functional components with hooks
- Implement proper error boundaries
- Follow React best practices
- Keep components small and focused

## Troubleshooting

### Common Issues

1. **API Connection Failed**: Verify `NEXT_PUBLIC_API_URL` in `.env.local`
2. **Build Errors**: Clear `.next` folder and rebuild
3. **Dependency Issues**: Delete `node_modules` and reinstall
4. **TypeScript Errors**: Run `pnpm type-check`

### Debug Mode

Enable debug logging:

```bash
DEBUG=* pnpm dev
```

## License

This project is proprietary to SCORMScopeAI . All rights reserved.
