"use client"

import type React from "react"
import { useState, useRef, useEffect } from "react"
import { Search, Star, Check, FileText, Play, Volume2, BarChart3, Clock, Send, ArrowLeft } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardContent } from "@/components/ui/card"
import ReactMarkdown from "react-markdown"

// Define message types
type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

export default function SCORMScopeAI() {
  const [searchQuery, setSearchQuery] = useState("")
  const [isSearching, setIsSearching] = useState(false)
  const [showChat, setShowChat] = useState(false)
  
  // Custom chat state management instead of useChat
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const [isLoading, setIsLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  // Additional effect to ensure scrolling after LLM response is complete
  useEffect(() => {
    if (!isLoading && messages.length > 0) {
      // Use setTimeout to ensure DOM is fully updated after response rendering
      setTimeout(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
      }, 100)
    }
  }, [isLoading, messages])

  const handleInitialSearch = async () => {
    if (!searchQuery.trim()) return

    setIsSearching(true)

    // Transition to chat mode after a brief delay
    setTimeout(async () => {
      setShowChat(true)
      setIsSearching(false)

      // Send the initial search query as a chat message
      await sendMessage(searchQuery)
    }, 1500)
  }

  const sendMessage = async (messageContent: string) => {
    if (!messageContent.trim()) return

    // Add user message
    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: messageContent,
    }

    setMessages(prev => [...prev, userMessage])
    setIsLoading(true)

    try {
      // Send to your existing FastAPI backend
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          prompt: messageContent,
        }),
      })

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const data = await response.json()
      
      // Add assistant response
      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: data.response || "Sorry, I couldn't process your request.",
      }

      setMessages(prev => [...prev, assistantMessage])
    } catch (error) {
      console.error('Error:', error)
      
      // Add error message
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: "Sorry, I encountered an error. Please try again later.",
      }

      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (input.trim()) {
      sendMessage(input)
      setInput("")
    }
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      handleInitialSearch()
    }
  }

  const resetToSearch = () => {
    setShowChat(false)
    setSearchQuery("")
    setMessages([])
    setInput("")
  }

  if (showChat) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-pink-400 via-purple-500 to-blue-600">
        <div className="absolute inset-0 bg-gradient-to-tl from-orange-400 via-red-400 to-pink-500 opacity-70"></div>
        <div className="absolute inset-0 bg-gradient-to-br from-blue-500 via-purple-600 to-indigo-700 opacity-80"></div>

        <div className="relative z-10 flex flex-col h-screen">
          {/* Chat Header */}
          <div className="bg-white/10 backdrop-blur-md border-b border-white/20 p-4">
            <div className="max-w-4xl mx-auto flex items-center justify-between">
              <div className="flex items-center gap-4">
                <Button onClick={resetToSearch} variant="ghost" size="sm" className="text-white hover:bg-white/20">
                  <ArrowLeft className="w-4 h-4 mr-2" />
                  Back to Search
                </Button>
                <div>
                  <h1 className="text-2xl font-bold text-white">SCORMScopeAI</h1>
                  <p className="text-sm text-white/80">Training Search Assistant</p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 bg-green-400 rounded-full animate-pulse"></div>
                <span className="text-white/80 text-sm">AI Assistant Active</span>
              </div>
            </div>
          </div>

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto p-4">
            <div className="max-w-4xl mx-auto space-y-6">
              {messages.length === 0 && (
                <div className="text-center py-12">
                  <div className="bg-white/10 backdrop-blur-md rounded-2xl p-8 inline-block">
                    <h3 className="text-xl font-semibold text-white mb-2">Welcome to SCORMScopeAI Chat</h3>
                    <p className="text-white/80">
                      Ask me anything about training content, SCORM packages, or learning materials.
                    </p>
                  </div>
                </div>
              )}

              {messages.map((message) => (
                <div key={message.id} className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-3xl rounded-2xl p-4 ${
                      message.role === "user"
                        ? "bg-teal-500 text-white ml-12"
                        : "bg-white/95 backdrop-blur-sm text-gray-800 mr-12"
                    }`}
                  >
                    {message.role === "assistant" && (
                      <div className="flex items-center gap-2 mb-2">
                        <div className="w-6 h-6 bg-gradient-to-r from-purple-500 to-teal-500 rounded-full flex items-center justify-center">
                          <Star className="w-3 h-3 text-white" />
                        </div>
                        <span className="text-sm font-medium text-gray-600">SCORMScopeAI</span>
                      </div>
                    )}
                    <div className="space-y-1">
                      <div className={`prose prose-sm max-w-none ${
                          message.role === "user"
                            ? "prose-invert"
                            : "prose-gray"
                        }`}>
                        <ReactMarkdown
                          components={{
                            // Custom styling for different elements
                            h1: ({ children }) => (
                              <h1 className={`text-xl font-bold mb-2 ${
                                message.role === "user" ? "text-white" : "text-gray-800"
                              }`}>
                                {children}
                              </h1>
                            ),
                            h2: ({ children }) => (
                              <h2 className={`text-lg font-semibold mb-2 ${
                                message.role === "user" ? "text-white" : "text-gray-800"
                              }`}>
                                {children}
                              </h2>
                            ),
                            h3: ({ children }) => (
                              <h3 className={`text-md font-semibold mb-1 ${
                                message.role === "user" ? "text-white" : "text-gray-800"
                              }`}>
                                {children}
                              </h3>
                            ),
                            p: ({ children }) => (
                              <p className={`mb-2 ${
                                message.role === "user" ? "text-white" : "text-gray-700"
                              }`}>
                                {children}
                              </p>
                            ),
                            ul: ({ children }) => (
                              <ul className={`list-disc list-inside mb-2 space-y-1 ${
                                message.role === "user" ? "text-white" : "text-gray-700"
                              }`}>
                                {children}
                              </ul>
                            ),
                            ol: ({ children }) => (
                              <ol className={`list-decimal list-inside mb-2 space-y-1 ${
                                message.role === "user" ? "text-white" : "text-gray-700"
                              }`}>
                                {children}
                              </ol>
                            ),
                            li: ({ children }) => (
                              <li className="mb-1">{children}</li>
                            ),
                            strong: ({ children }) => (
                              <strong className={`font-bold ${
                                message.role === "user" ? "text-white" : "text-gray-800"
                              }`}>
                                {children}
                              </strong>
                            ),
                            em: ({ children }) => (
                              <em className={`italic ${
                                message.role === "user" ? "text-white/90" : "text-gray-600"
                              }`}>
                                {children}
                              </em>
                            ),
                            code: ({ children }) => (
                              <code className={`px-1 py-0.5 rounded text-sm font-mono ${
                                message.role === "user" 
                                  ? "bg-teal-600 text-white" 
                                  : "bg-gray-200 text-gray-800"
                              }`}>
                                {children}
                              </code>
                            ),
                            pre: ({ children }) => (
                              <pre className={`p-3 rounded-lg overflow-x-auto text-sm font-mono ${
                                message.role === "user" 
                                  ? "bg-teal-600 text-white" 
                                  : "bg-gray-200 text-gray-800"
                              }`}>
                                {children}
                              </pre>
                            ),
                            blockquote: ({ children }) => (
                              <blockquote className={`border-l-4 pl-4 py-2 my-2 ${
                                message.role === "user" 
                                  ? "border-white/50 bg-teal-600/50" 
                                  : "border-gray-300 bg-gray-50"
                              }`}>
                                {children}
                              </blockquote>
                            ),
                            a: ({ children, href }) => (
                              <a 
                                href={href} 
                                className={`underline hover:no-underline ${
                                  message.role === "user" 
                                    ? "text-white hover:text-white/80" 
                                    : "text-blue-600 hover:text-blue-800"
                                }`}
                                target="_blank" 
                                rel="noopener noreferrer"
                              >
                                {children}
                              </a>
                            ),
                          }}
                        >
                          {message.content}
                        </ReactMarkdown>
                      </div>
                    </div>
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="flex justify-start">
                  <div className="max-w-3xl bg-white/95 backdrop-blur-sm rounded-2xl p-4 mr-12">
                    <div className="flex items-center gap-2 mb-2">
                      <div className="w-6 h-6 bg-gradient-to-r from-purple-500 to-teal-500 rounded-full flex items-center justify-center">
                        <Star className="w-3 h-3 text-white" />
                      </div>
                      <span className="text-sm font-medium text-gray-600">SCORMScopeAI</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="flex gap-1">
                        <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"></div>
                        <div
                          className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                          style={{ animationDelay: "0.1s" }}
                        ></div>
                        <div
                          className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                          style={{ animationDelay: "0.2s" }}
                        ></div>
                      </div>
                      <span className="text-sm text-gray-500">Thinking...</span>
                    </div>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          </div>

          {/* Chat Input */}
          <div className="bg-white/10 backdrop-blur-md border-t border-white/20 p-4">
            <div className="max-w-4xl mx-auto">
              <form onSubmit={handleSubmit} className="flex gap-3">
                <Input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask about training content, SCORM packages, or learning materials..."
                  className="flex-1 bg-white/90 backdrop-blur-sm border-white/30 text-gray-800 placeholder:text-gray-500 py-3 px-4 rounded-xl"
                  disabled={isLoading}
                />
                <Button
                  type="submit"
                  disabled={isLoading || !input.trim()}
                  className="bg-teal-500 hover:bg-teal-600 px-6 py-3 rounded-xl"
                >
                  <Send className="w-5 h-5" />
                </Button>
              </form>
            </div>
          </div>
        </div>
      </div>
    )
  }

  // Original search interface (unchanged)
  return (
    <div className="min-h-screen relative overflow-hidden">
      {/* Animated Gradient Background */}
      <div className="absolute inset-0 bg-gradient-to-br from-pink-400 via-purple-500 to-blue-600">
        <div className="absolute inset-0 bg-gradient-to-tl from-orange-400 via-red-400 to-pink-500 opacity-70"></div>
        <div className="absolute inset-0 bg-gradient-to-br from-blue-500 via-purple-600 to-indigo-700 opacity-80"></div>
      </div>

      {/* Floating Shapes */}
      <div className="absolute top-10 left-10 w-4 h-4 bg-yellow-300 rounded-full opacity-60 animate-pulse"></div>
      <div className="absolute top-32 right-20 w-3 h-3 bg-cyan-300 rounded-full opacity-70 animate-bounce"></div>
      <div className="absolute bottom-20 left-16 w-2 h-2 bg-pink-300 rounded-full opacity-50"></div>
      <div className="absolute bottom-40 right-32 w-3 h-3 bg-orange-300 rounded-full opacity-60 animate-pulse"></div>

      {/* Main Content */}
      <div className="relative z-10 flex flex-col items-center justify-center min-h-screen p-4">
        {/* Header */}
        <div className="text-center mb-12">
          <h1 className="text-6xl md:text-8xl font-bold text-white mb-4 tracking-tight">
            SCORM<span className="text-gray-200">Scope</span>AI
          </h1>
          <p className="text-2xl md:text-3xl text-yellow-300 font-semibold">Training Search Platform</p>
        </div>

        {/* Browser Window Mockup */}
        <div className="w-full max-w-4xl">
          <Card className="bg-white/95 backdrop-blur-sm shadow-2xl rounded-2xl overflow-hidden">
            {/* Browser Header */}
            <div className="bg-gray-100 px-4 py-3 flex items-center gap-2">
              <div className="flex gap-2">
                <div className="w-3 h-3 bg-red-500 rounded-full"></div>
                <div className="w-3 h-3 bg-yellow-500 rounded-full"></div>
                <div className="w-3 h-3 bg-green-500 rounded-full"></div>
              </div>
            </div>

            <CardContent className="p-8">
              {/* Unified Search Header */}
              <div className="text-center mb-8">
                <div className="inline-block bg-teal-500 text-white px-6 py-2 rounded-full text-lg font-semibold">
                  Unified Search
                </div>
              </div>

              {/* Search Bar */}
              <div className="relative mb-8">
                <div className="flex">
                  <Input
                    type="text"
                    placeholder="Search for training content, ask questions, or describe what you need..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyPress={handleKeyPress}
                    className="text-lg py-6 px-6 rounded-l-full border-2 border-gray-200 focus:border-teal-500 text-gray-600 placeholder:text-gray-400"
                  />
                  <Button
                    onClick={handleInitialSearch}
                    disabled={isSearching}
                    className="bg-teal-500 hover:bg-teal-600 px-8 py-6 rounded-r-full"
                  >
                    <Search className="w-6 h-6" />
                  </Button>
                </div>
              </div>

              {/* Feature Cards Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
                {/* AI-Powered Understanding */}
                <Card className="bg-indigo-600 text-white col-span-1 md:col-span-2">
                  <CardContent className="p-6 flex items-center gap-4">
                    <Star className="w-8 h-8" />
                    <div>
                      <h3 className="text-xl font-bold">AI-Powered</h3>
                      <p className="text-lg">Understanding</p>
                    </div>
                  </CardContent>
                </Card>

                {/* Multi-Format Support */}
                <Card className="bg-orange-500 text-white col-span-1 md:col-span-2">
                  <CardContent className="p-6 flex items-center gap-4">
                    <Check className="w-8 h-8" />
                    <div>
                      <h3 className="text-xl font-bold">Multi-Format</h3>
                      <p className="text-lg">Support</p>
                    </div>
                  </CardContent>
                </Card>

                {/* Format Icons */}
                <Card className="bg-purple-600 text-white">
                  <CardContent className="p-6 flex flex-col items-center justify-center text-center">
                    <FileText className="w-8 h-8 mb-2" />
                    <p className="font-bold text-lg">PDF</p>
                  </CardContent>
                </Card>

                <Card className="bg-red-500 text-white">
                  <CardContent className="p-6 flex flex-col items-center justify-center text-center">
                    <Play className="w-8 h-8 mb-2" />
                    <p className="font-bold text-lg">Video</p>
                  </CardContent>
                </Card>

                <Card className="bg-teal-500 text-white">
                  <CardContent className="p-6 flex flex-col items-center justify-center text-center">
                    <Volume2 className="w-8 h-8 mb-2" />
                    <p className="font-bold text-lg">Audio</p>
                  </CardContent>
                </Card>

                <Card className="bg-blue-600 text-white">
                  <CardContent className="p-6 flex items-center gap-3">
                    <BarChart3 className="w-6 h-6" />
                    <div>
                    </div>
                  </CardContent>
                </Card>
              </div>

              {/* Progress Bars and Time Savings */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Progress Bars */}
                <div className="lg:col-span-2 space-y-3">
                  <div className="flex items-center gap-3">
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}