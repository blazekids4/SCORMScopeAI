# Prompts

looking for any image that references 'emergency dump pond 7

python llm_search_local.py "looking for any documents that reference 'Training Requirements'" --chat

python llm_search_local.py "mine entry" --exclude js html css xml

python llm_search_local.py "safety procedures" --exclude js

## Exclude .js files and search only in PDFs

python llm_search_local.py "compliance" -t pdf --exclude js

python llm_search_local.py "tailings" -t pdf

## Exclude .js files with enhanced search

python llm_search_local.py "emergency procedures" --exclude js --enhance

## Full chat mode excluding web files

python llm_search_local.py "safety training" --exclude js html css --chat

Alternative: Using OData filter syntax directly
If you want more control, you can also modify the existing functions to accept a raw filter:

## Add this argument to the parser

parser.add_argument("--filter", help="Raw OData filter expression")

## Then in the search logic

if args.filter:
results = search_hybrid(args.query, enhanced_query=enhanced_query, top=args.top, filters=args.filter)

This would allow:

## Using raw OData filter

python llm_search_local.py "safety" --filter "fileExtension ne '.js' and fileExtension ne '.html'"

The --exclude option is more user-friendly as it automatically handles the filter construction for you.
