import re

# Read the azure_vid_indexer.py file
with open('azure_vid_indexer.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the VideoProcessor class and the misplaced methods
lines = content.split('\n')
fixed_lines = []
i = 0

while i < len(lines):
    line = lines[i]
    
    # Check if this is the save_unified_insights method at wrong indentation
    if line.strip() == 'def save_unified_insights(self):' and not line.startswith('    '):
        # This method should be inside VideoProcessor class
        # Add proper indentation (4 spaces for method)
        fixed_lines.append('    def save_unified_insights(self):')
        i += 1
        # Process the method body
        while i < len(lines) and (lines[i].startswith('    ') or lines[i].strip() == ''):
            if lines[i].strip() != '':
                # Add 4 more spaces to method body
                fixed_lines.append('    ' + lines[i])
            else:
                fixed_lines.append(lines[i])
            i += 1
        continue
    
    # Check if this is the save_job_report method at wrong indentation
    elif line.strip() == 'def save_job_report(self):' and not line.startswith('    '):
        # This method should be inside VideoProcessor class
        fixed_lines.append('    def save_job_report(self):')
        i += 1
        # Process the method body
        while i < len(lines) and (lines[i].startswith('    ') or lines[i].strip() == ''):
            if lines[i].strip() != '':
                # Add 4 more spaces to method body
                fixed_lines.append('    ' + lines[i])
            else:
                fixed_lines.append(lines[i])
            i += 1
        continue
    
    # Normal line, keep as is
    fixed_lines.append(line)
    i += 1

# Write the fixed content back
with open('azure_vid_indexer.py', 'w', encoding='utf-8') as f:
    f.write('\n'.join(fixed_lines))

print("✓ Fixed the indentation of save_unified_insights and save_job_report methods")
print("  These methods are now properly part of the VideoProcessor class")