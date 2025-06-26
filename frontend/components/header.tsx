import Image from "next/image"
import { Button } from "@/components/ui/button"

export default function Header() {
  return (
    <header className="sticky top-0 z-10 bg-white border-b border-gray-200">
      <div className="container mx-auto px-4 py-3 flex items-center justify-between">
        <div className="flex items-center">
          <div className="relative h-12 w-36">
            <Image src="/SCORMScopeAI-logo.jpg" alt="SCORMScopeAI Logo" fill className="object-contain" priority />
          </div>
        </div>
{/* 
        <nav className="hidden md:flex items-center space-x-8">
          <a href="#" className="text-gray-700 hover:text-green-600 font-medium">
            Members
          </a>
          <a href="#" className="text-gray-700 hover:text-green-600 font-medium">
            Employers
          </a>
          <a href="#" className="text-gray-700 hover:text-green-600 font-medium">
            Investments
          </a>
          <a href="#" className="text-gray-700 hover:text-green-600 font-medium">
            About
          </a>
        </nav>

        <Button className="bg-green-600 hover:bg-green-700 text-white">Sign In</Button> */}
      
      </div>
    </header>
  )
}
