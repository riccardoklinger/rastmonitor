'use client'

import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

const tabs = ['about', 'apiusage', 'help'] as const
type Tab = typeof tabs[number]

export default function AboutTabs({
  content,
  labels,
}: {
  content: Record<Tab, ReactNode>
  labels: Record<Tab, string>
}) {
  const [activeTab, setActiveTab] = useState<Tab>('about')
  const id = useId()
  const buttons = useRef<(HTMLButtonElement | null)[]>([])

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number
    switch (event.key) {
      case 'ArrowRight':
        nextIndex = (index + 1) % tabs.length
        break
      case 'ArrowLeft':
        nextIndex = (index + tabs.length - 1) % tabs.length
        break
      case 'Home':
        nextIndex = 0
        break
      case 'End':
        nextIndex = tabs.length - 1
        break
      default:
        return
    }

    event.preventDefault()
    setActiveTab(tabs[nextIndex])
    buttons.current[nextIndex]?.focus()
  }

  return (
    <div className="space-y-6">
      <div role="tablist" aria-label={labels.about} className="flex border-b border-gray-200">
        {tabs.map((tab, index) => (
          <button
            key={tab}
            ref={button => { buttons.current[index] = button }}
            type="button"
            role="tab"
            id={`${id}-tab-${tab}`}
            aria-controls={`${id}-panel-${tab}`}
            aria-selected={activeTab === tab}
            tabIndex={activeTab === tab ? 0 : -1}
            onClick={() => setActiveTab(tab)}
            onKeyDown={event => handleKeyDown(event, index)}
            className={`flex-1 border-b-2 px-3 py-3 text-sm font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 ${
              activeTab === tab
                ? 'border-blue-600 text-blue-600'
                : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
            }`}
          >
            {labels[tab]}
          </button>
        ))}
      </div>

      {tabs.map(tab => (
        <div
          key={tab}
          role="tabpanel"
          id={`${id}-panel-${tab}`}
          aria-labelledby={`${id}-tab-${tab}`}
          hidden={activeTab !== tab}
          tabIndex={0}
          className="space-y-6 rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-600"
        >
          {content[tab]}
        </div>
      ))}
    </div>
  )
}
