"use client";

import type React from "react";
import { useRef, useEffect, useState } from "react";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Send, Bot, User } from "lucide-react";
import Image from "next/image";
import ReactMarkdown from "react-markdown";

// Define message types
type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

export default function SCORMScopeAISCORMChatbot() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Additional effect to ensure scrolling after LLM response is complete
  useEffect(() => {
    if (!isLoading && messages.length > 0) {
      // Use setTimeout to ensure DOM is fully updated after response rendering
      setTimeout(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
      }, 100);
    }
  }, [isLoading, messages]);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setInput(e.target.value);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!input.trim()) return;

    // Add user message to chat
    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: input,
    };

    setMessages((prev) => [...prev, userMessage]);
    setIsLoading(true);
    setInput("");

    try {
      // Send request to FastAPI backend
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          prompt: input,
        }),
      });

      if (!response.ok) {
        throw new Error("Failed to get response from server");
      }

      const data = await response.json();

      // Add assistant response to chat
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          role: "assistant",
          content: data.response,
        },
      ]);
    } catch (error) {
      console.error("Error:", error);
      // Add error message
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          role: "assistant",
          content: "Sorry, I encountered an error. Please try again later.",
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSuggestionClick = (suggestion: string) => {
    setInput(suggestion);
    // Trigger submit on suggestion click
    handleSubmit(new Event("submit") as unknown as React.FormEvent);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-800 to-blue-900">
      <div className="container mx-auto px-4 py-8">
        {/* <Header /> */}
        <div className="flex items-center justify-center mb-8">
          <div className="bg-white rounded-lg p-4 shadow-lg">
            <Image
              src="/SCORMScopeAI-logo.jpg"
              alt="SCORMScopeAI Logo"
              width={75}
              height={75}
              className="object-contain"
            />
          </div>
        </div>

        {/* Main Chat Interface */}
        <Card className="max-w-8xl mx-auto shadow-2xl">
          <CardHeader className="bg-white border-b">
            <div className="text-center">
              <h1 className="text-2xl font-bold text-blue-800">
                SCORM Training Assistant
              </h1>
              <p className="text-gray-600 mt-2">
                Ask questions about your training materials and get instant
                insights
              </p>
            </div>
          </CardHeader>

          <CardContent className="p-0">
            <ScrollArea className="h-[900px] px-6 py-12">
              {messages.length === 0 ? (
                <div className="text-center text-gray-500 mt-20">
                  <Bot className="mx-auto mb-4 h-12 w-12 text-blue-600" />
                  <h3 className="text-lg font-semibold mb-2">
                    Welcome to the SCORM Training Assistant
                  </h3>
                  <p>
                    Start by asking a question about your training materials,
                    such as:
                  </p>
                  <ul className="mt-4 space-y-2 text-sm">
                    <li>
                      • "What safety protocols are covered?  Can you cite your sources?"
                    </li>
                    <li>• "Summarize the environmental compliance modules"</li>
                    <li>
                      • "Summarize the audio files in the scorm package?"
                    </li>
                  </ul>
                </div>
              ) : (
                <div className="space-y-4">
                  {messages.map((message) => (
                    <div
                      key={message.id}
                      className={`flex items-start space-x-3 ${
                        message.role === "user"
                          ? "justify-end"
                          : "justify-start"
                      }`}
                    >
                      {message.role === "assistant" && (
                        <div className="flex-shrink-0 w-8 h-8 bg-blue-600 rounded-full flex items-center justify-center">
                          <Bot className="w-4 h-4 text-white" />
                        </div>
                      )}

                      <div
                        className={`max-w-[90%] p-3 rounded-lg ${
                          message.role === "user"
                            ? "bg-blue-600 text-white"
                            : "bg-gray-100 text-gray-800"
                        }`}
                      >
                        <div className="space-y-1">
                          <ReactMarkdown
                          
                          >
                            {message.content}
                          </ReactMarkdown>
                        </div>
                      </div>

                      {message.role === "user" && (
                        <div className="flex-shrink-0 w-8 h-8 bg-gray-600 rounded-full flex items-center justify-center">
                          <User className="w-4 h-4 text-white" />
                        </div>
                      )}
                    </div>
                  ))}

                  {isLoading && (
                    <div className="flex items-start space-x-3">
                      <div className="flex-shrink-0 w-8 h-8 bg-blue-600 rounded-full flex items-center justify-center">
                        <Bot className="w-4 h-4 text-white" />
                      </div>
                      <div className="bg-gray-100 p-3 rounded-lg">
                        <div className="flex space-x-1">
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
                      </div>
                    </div>
                  )}
                </div>
              )}
              <div ref={messagesEndRef} />
            </ScrollArea>
          </CardContent>
          <CardFooter className="border-t bg-gray-50">
            <form onSubmit={handleSubmit} className="flex w-full space-x-2">
              <Input
                value={input}
                onChange={handleInputChange}
                placeholder="Ask about your SCORM training materials..."
                className="flex-grow"
                disabled={isLoading}
              />
              <Button
                type="submit"
                disabled={isLoading || !input.trim()}
                className="bg-blue-600 hover:bg-blue-700"
              >
                <Send className="w-4 h-4" />
              </Button>
            </form>
          </CardFooter>
        </Card>

        {/* Footer */}
        <div className="text-center mt-4 text-white/80">
          <p className="text-sm">
            Powered by SCORMScopeAI's AI-Enhanced Training Platform
          </p>
        </div>
      </div>
    </div>
  );
}
