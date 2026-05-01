import os
import json
import re
from pathlib import Path
from typing import Optional, Dict, Any, List, Union
from datetime import datetime

import pandas as pd
import numpy as np


class DataProcessor:
    def __init__(self):
        self.supported_formats = {
            'excel': ['.xlsx', '.xls', '.xlsm'],
            'csv': ['.csv'],
            'json': ['.json'],
            'markdown': ['.md', '.markdown'],
            'text': ['.txt', '.text']
        }
    
    def detect_source_type(self, source: Union[str, Path, bytes]) -> str:
        if isinstance(source, bytes):
            return 'binary'
        
        if isinstance(source, Path):
            source = str(source)
        
        if os.path.isfile(source):
            ext = Path(source).suffix.lower()
            for source_type, extensions in self.supported_formats.items():
                if ext in extensions:
                    return source_type
        
        if self._is_git_log_format(source):
            return 'git_log'
        
        if self._is_json_string(source):
            return 'json_string'
        
        return 'text'
    
    def _is_git_log_format(self, content: str) -> bool:
        git_log_patterns = [
            r'commit\s+[a-f0-9]{7,}',
            r'Author:\s+.+<.+@.+>',
            r'Date:\s+\w{3}\s+\w{3}\s+\d{1,2}',
            r'^[+\-].*$'
        ]
        matches = 0
        for pattern in git_log_patterns:
            if re.search(pattern, content, re.MULTILINE):
                matches += 1
        return matches >= 2
    
    def _is_json_string(self, content: str) -> bool:
        try:
            json.loads(content)
            return True
        except (json.JSONDecodeError, TypeError):
            return False
    
    def process_file(self, file_path: Union[str, Path]) -> Dict[str, Any]:
        file_path = Path(file_path)
        source_type = self.detect_source_type(file_path)
        
        if source_type == 'excel':
            return self._process_excel(file_path)
        elif source_type == 'csv':
            return self._process_csv(file_path)
        elif source_type == 'json':
            return self._process_json(file_path)
        elif source_type in ['markdown', 'text']:
            return self._process_text(file_path)
        else:
            return {
                'type': 'unknown',
                'error': f'Unsupported file format: {file_path.suffix}'
            }
    
    def _process_excel(self, file_path: Path) -> Dict[str, Any]:
        try:
            excel_file = pd.ExcelFile(file_path)
            sheets_data = {}
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                sheets_data[sheet_name] = {
                    'columns': list(df.columns),
                    'row_count': len(df),
                    'data': self._dataframe_to_serializable(df),
                    'summary': self._generate_data_summary(df),
                    'chart_suggestions': self._suggest_charts(df, sheet_name)
                }
            
            return {
                'type': 'excel',
                'file_name': file_path.name,
                'sheets': list(excel_file.sheet_names),
                'sheets_data': sheets_data,
                'preview': self._generate_preview(sheets_data)
            }
        except Exception as e:
            return {
                'type': 'excel',
                'file_name': file_path.name,
                'error': str(e)
            }
    
    def _process_csv(self, file_path: Path) -> Dict[str, Any]:
        try:
            df = pd.read_csv(file_path, encoding='utf-8')
        except UnicodeDecodeError:
            df = pd.read_csv(file_path, encoding='gbk')
        except Exception as e:
            return {
                'type': 'csv',
                'file_name': file_path.name,
                'error': str(e)
            }
        
        return {
            'type': 'csv',
            'file_name': file_path.name,
            'columns': list(df.columns),
            'row_count': len(df),
            'data': self._dataframe_to_serializable(df),
            'summary': self._generate_data_summary(df),
            'chart_suggestions': self._suggest_charts(df, 'main'),
            'preview': self._generate_df_preview(df)
        }
    
    def _process_json(self, file_path: Path) -> Dict[str, Any]:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            return {
                'type': 'json',
                'file_name': file_path.name,
                'data': data,
                'structure': self._analyze_json_structure(data),
                'preview': self._generate_json_preview(data)
            }
        except Exception as e:
            return {
                'type': 'json',
                'file_name': file_path.name,
                'error': str(e)
            }
    
    def _process_text(self, file_path: Path) -> Dict[str, Any]:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            with open(file_path, 'r', encoding='gbk') as f:
                content = f.read()
        
        source_type = 'markdown' if file_path.suffix.lower() in ['.md', '.markdown'] else 'text'
        
        return {
            'type': source_type,
            'file_name': file_path.name,
            'content': content,
            'length': len(content),
            'lines': content.count('\n') + 1,
            'summary': self._summarize_text(content)
        }
    
    def process_git_log(self, content: str) -> Dict[str, Any]:
        commits = self._parse_git_log(content)
        
        return {
            'type': 'git_log',
            'commit_count': len(commits),
            'commits': commits,
            'summary': self._summarize_git_log(commits),
            'chart_data': self._generate_git_chart_data(commits)
        }
    
    def _parse_git_log(self, content: str) -> List[Dict[str, Any]]:
        commits = []
        current_commit = None
        
        lines = content.split('\n')
        for line in lines:
            commit_match = re.match(r'commit\s+([a-f0-9]{7,})', line)
            if commit_match:
                if current_commit:
                    commits.append(current_commit)
                current_commit = {
                    'hash': commit_match.group(1),
                    'author': '',
                    'date': '',
                    'message': '',
                    'changes': {'added': 0, 'deleted': 0, 'files': []}
                }
                continue
            
            if current_commit is None:
                continue
            
            author_match = re.match(r'Author:\s+(.+)', line)
            if author_match:
                current_commit['author'] = author_match.group(1)
                continue
            
            date_match = re.match(r'Date:\s+(.+)', line)
            if date_match:
                current_commit['date'] = date_match.group(1)
                continue
            
            if line.strip() and not line.startswith('    '):
                file_change = self._parse_file_change(line)
                if file_change:
                    current_commit['changes']['added'] += file_change.get('added', 0)
                    current_commit['changes']['deleted'] += file_change.get('deleted', 0)
                    if file_change.get('file'):
                        current_commit['changes']['files'].append(file_change['file'])
            
            if line.startswith('    '):
                current_commit['message'] += line[4:] + '\n'
        
        if current_commit:
            commits.append(current_commit)
        
        return commits
    
    def _parse_file_change(self, line: str) -> Optional[Dict[str, Any]]:
        stat_match = re.match(r'\s*(\d+)\s*\+*\s*(\d*)\s*-*\s*(.+)', line)
        if stat_match:
            return {
                'added': int(stat_match.group(1)) if stat_match.group(1) else 0,
                'deleted': int(stat_match.group(2)) if stat_match.group(2) else 0,
                'file': stat_match.group(3)
            }
        return None
    
    def _dataframe_to_serializable(self, df: pd.DataFrame) -> Dict[str, Any]:
        df_clean = df.fillna('')
        return {
            'records': df_clean.to_dict(orient='records'),
            'columns': list(df.columns)
        }
    
    def _generate_data_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        summary = {
            'shape': {'rows': len(df), 'columns': len(df.columns)},
            'columns': [],
            'numeric_columns': [],
            'categorical_columns': []
        }
        
        for col in df.columns:
            col_info = {
                'name': col,
                'dtype': str(df[col].dtype),
                'non_null_count': int(df[col].notna().sum()),
                'null_count': int(df[col].isna().sum())
            }
            
            if pd.api.types.is_numeric_dtype(df[col]):
                col_info['stats'] = {
                    'min': float(df[col].min()) if not df[col].isna().all() else None,
                    'max': float(df[col].max()) if not df[col].isna().all() else None,
                    'mean': float(df[col].mean()) if not df[col].isna().all() else None,
                    'median': float(df[col].median()) if not df[col].isna().all() else None
                }
                summary['numeric_columns'].append(col)
            else:
                unique_count = df[col].nunique()
                col_info['unique_count'] = int(unique_count)
                col_info['top_values'] = df[col].value_counts().head(5).to_dict()
                summary['categorical_columns'].append(col)
            
            summary['columns'].append(col_info)
        
        return summary
    
    def _suggest_charts(self, df: pd.DataFrame, sheet_name: str) -> List[Dict[str, Any]]:
        suggestions = []
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        
        if len(numeric_cols) >= 2:
            suggestions.append({
                'type': 'line',
                'title': f'{sheet_name} - 趋势分析',
                'description': '适合展示数据随时间或序列的变化趋势',
                'suggested_x': categorical_cols[0] if categorical_cols else numeric_cols[0],
                'suggested_y': numeric_cols[:3]
            })
        
        if len(numeric_cols) >= 1 and len(categorical_cols) >= 1:
            suggestions.append({
                'type': 'bar',
                'title': f'{sheet_name} - 分类对比',
                'description': '适合对比不同分类的数据',
                'suggested_x': categorical_cols[0],
                'suggested_y': numeric_cols[:5]
            })
        
        if len(numeric_cols) >= 1:
            suggestions.append({
                'type': 'pie',
                'title': f'{sheet_name} - 占比分析',
                'description': '适合展示各部分占总体的比例',
                'suggested_labels': categorical_cols[0] if categorical_cols else None,
                'suggested_values': numeric_cols[0]
            })
        
        if len(numeric_cols) >= 2:
            suggestions.append({
                'type': 'scatter',
                'title': f'{sheet_name} - 相关性分析',
                'description': '适合展示两个变量之间的关系',
                'suggested_x': numeric_cols[0],
                'suggested_y': numeric_cols[1]
            })
        
        return suggestions
    
    def _generate_preview(self, sheets_data: Dict[str, Any]) -> str:
        preview_lines = ["Excel文件预览："]
        for sheet_name, data in sheets_data.items():
            preview_lines.append(f"\n【工作表: {sheet_name}】")
            preview_lines.append(f"  列数: {len(data['columns'])}")
            preview_lines.append(f"  行数: {data['row_count']}")
            preview_lines.append(f"  列名: {', '.join(data['columns'][:5])}{'...' if len(data['columns']) > 5 else ''}")
            
            if data['data']['records']:
                first_row = data['data']['records'][0]
                values = [str(v)[:30] for v in list(first_row.values())[:5]]
                preview_lines.append(f"  首行示例: {', '.join(values)}")
        
        return '\n'.join(preview_lines)
    
    def _generate_df_preview(self, df: pd.DataFrame, max_rows: int = 5) -> str:
        preview = df.head(max_rows).to_string()
        return f"数据预览（前{min(max_rows, len(df))}行）:\n{preview}"
    
    def _analyze_json_structure(self, data: Any, depth: int = 0) -> Dict[str, Any]:
        if depth > 3:
            return {'type': 'nested', 'preview': str(data)[:100]}
        
        if isinstance(data, dict):
            return {
                'type': 'object',
                'keys': list(data.keys()),
                'properties': {k: self._analyze_json_structure(v, depth + 1) for k, v in data.items()}
            }
        elif isinstance(data, list):
            if len(data) > 0:
                return {
                    'type': 'array',
                    'length': len(data),
                    'item_type': self._analyze_json_structure(data[0], depth + 1)
                }
            return {'type': 'array', 'length': 0}
        else:
            return {'type': type(data).__name__, 'value': str(data)[:50]}
    
    def _generate_json_preview(self, data: Any) -> str:
        json_str = json.dumps(data, ensure_ascii=False, indent=2)
        if len(json_str) > 2000:
            json_str = json_str[:2000] + "\n... (数据已截断)"
        return json_str
    
    def _summarize_text(self, content: str, max_sentences: int = 5) -> str:
        sentences = re.split(r'[。！？\n]+', content)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if len(sentences) <= max_sentences:
            return ' '.join(sentences)
        
        return ' '.join(sentences[:max_sentences]) + '...'
    
    def _summarize_git_log(self, commits: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not commits:
            return {'commit_count': 0}
        
        authors = {}
        total_added = 0
        total_deleted = 0
        
        for commit in commits:
            author = commit.get('author', 'Unknown')
            authors[author] = authors.get(author, 0) + 1
            total_added += commit.get('changes', {}).get('added', 0)
            total_deleted += commit.get('changes', {}).get('deleted', 0)
        
        return {
            'commit_count': len(commits),
            'authors': authors,
            'top_authors': sorted(authors.items(), key=lambda x: x[1], reverse=True)[:5],
            'total_lines_added': total_added,
            'total_lines_deleted': total_deleted,
            'first_commit_date': commits[-1].get('date') if commits else None,
            'last_commit_date': commits[0].get('date') if commits else None
        }
    
    def _generate_git_chart_data(self, commits: List[Dict[str, Any]]) -> Dict[str, Any]:
        daily_commits = {}
        
        for commit in commits:
            date_str = commit.get('date', '')
            date_match = re.search(r'(\w{3}\s+\w{3}\s+\d{1,2})', date_str)
            if date_match:
                day_key = date_match.group(1)
                daily_commits[day_key] = daily_commits.get(day_key, 0) + 1
        
        return {
            'daily_commits': {
                'labels': list(daily_commits.keys())[:20],
                'values': list(daily_commits.values())[:20]
            }
        }
    
    def prepare_for_llm(self, processed_data: Dict[str, Any]) -> str:
        lines = ["### 数据源信息 ###"]
        
        data_type = processed_data.get('type', 'unknown')
        lines.append(f"数据类型: {data_type}")
        
        if data_type in ['excel', 'csv']:
            if data_type == 'excel':
                lines.append(f"工作表: {processed_data.get('sheets', [])}")
                for sheet_name, sheet_data in processed_data.get('sheets_data', {}).items():
                    lines.append(f"\n--- 工作表: {sheet_name} ---")
                    lines.append(f"列数: {len(sheet_data.get('columns', []))}")
                    lines.append(f"行数: {sheet_data.get('row_count', 0)}")
                    lines.append(f"列名: {sheet_data.get('columns', [])}")
                    
                    summary = sheet_data.get('summary', {})
                    if summary.get('numeric_columns'):
                        lines.append(f"数值列: {summary.get('numeric_columns', [])}")
            else:
                lines.append(f"列数: {len(processed_data.get('columns', []))}")
                lines.append(f"行数: {processed_data.get('row_count', 0)}")
                lines.append(f"列名: {processed_data.get('columns', [])}")
                
                suggestions = processed_data.get('chart_suggestions', [])
                if suggestions:
                    lines.append(f"\n推荐图表:")
                    for s in suggestions:
                        lines.append(f"  - {s.get('type')}: {s.get('title')}")
        
        elif data_type == 'git_log':
            lines.append(f"提交数量: {processed_data.get('commit_count', 0)}")
            summary = processed_data.get('summary', {})
            if summary:
                lines.append(f"贡献者: {list(summary.get('authors', {}).keys())}")
                lines.append(f"新增代码行: {summary.get('total_lines_added', 0)}")
                lines.append(f"删除代码行: {summary.get('total_lines_deleted', 0)}")
        
        elif data_type in ['text', 'markdown']:
            lines.append(f"字符数: {processed_data.get('length', 0)}")
            lines.append(f"行数: {processed_data.get('lines', 0)}")
            lines.append(f"\n内容摘要:\n{processed_data.get('summary', '')}")
        
        elif data_type == 'json':
            lines.append(f"\n结构: {json.dumps(processed_data.get('structure', {}), ensure_ascii=False, indent=2)[:500]}")
        
        if 'preview' in processed_data:
            lines.append(f"\n{processed_data['preview']}")
        
        return '\n'.join(lines)
