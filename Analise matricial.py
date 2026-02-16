# ANÁLISE MATRICIAL DE TRELIÇA PLANA EM PYTHON
# Sistema completo para análise estrutural de treliças 2D usando o Método da Rigidez Direta
#
# Copyright (c) 2026 Valdemir de França e Silva
# SPDX-License-Identifier: MIT
#
# Este software é licenciado sob a MIT License - veja o arquivo LICENSE na raiz do projeto
# para mais detalhes ou em https://opensource.org/licenses/MIT
#

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Circle, Polygon, Rectangle, Patch, FancyArrow
import json
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Tuple, Dict, Optional, Any
import numpy.linalg as la
import pandas as pd
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

# ============================================================================
# CLASSES DE DADOS ESTRUTURADOS
# ============================================================================

@dataclass
class Node:
    """Representa um nó da estrutura com coordenadas"""
    id: int
    x: float
    y: float
    
@dataclass
class Material:
    """Propriedades de um material"""
    name: str
    E: float           # Módulo de elasticidade (Pa)
    density: float     # Densidade (kg/m³)
    color: str         # Cor para visualização
    yield_strength: Optional[float] = None  # Tensão de escoamento (Pa)

@dataclass
class Element:
    """Representa um elemento de treliça"""
    id: int
    node_i: int       # ID do nó inicial
    node_j: int       # ID do nó final
    material: str     # Nome do material
    area: float       # Área da seção (m²)
    length: float     # Comprimento do elemento
    angle: float      # Ângulo em relação ao eixo X (rad)
    
@dataclass
class Constraint:
    """Condição de contorno"""
    node_id: int
    type: str         # "FIXO", "MOVEL", "ENGASTE"
    angle: float      # Ângulo de orientação para apoio móvel (graus)
    
@dataclass
class Load:
    """Carga aplicada em um nó"""
    node_id: int
    fx: float         # Força em X (kN)
    fy: float         # Força em Y (kN)
    
@dataclass
class AnalysisResults:
    """Resultados da análise estrutural"""
    displacements: np.ndarray    # Deslocamentos nodais (m)
    forces_axial: np.ndarray     # Forças axiais (kN)
    stresses: np.ndarray         # Tensões (Pa)
    reactions: Dict[int, Dict[str, float]]  # Reações de apoio
    success: bool                # Status da análise
    error_message: Optional[str] = None

# ============================================================================
# NÚCLEO DA ANÁLISE ESTRUTURAL
# ============================================================================

class StructuralAnalyzer:
    """Motor de análise estrutural baseado no Método da Rigidez Direta"""
    
    # Materiais predefinidos com propriedades completas
    DEFAULT_MATERIALS = {
        'Aço': Material('Aço', 210e9, 7850, '#2E86AB', 250e6),
        'Alumínio': Material('Alumínio', 69e9, 2700, '#A23B72', 150e6),
        'Fibra Carbono': Material('Fibra Carbono', 230e9, 1750, '#F18F01', 600e6),
        'Concreto': Material('Concreto', 30e9, 2400, '#6D6875', 25e6),
        'Madeira': Material('Madeira', 12e9, 600, '#8B4513', 40e6)
    }
    
    # Constantes
    DEFORMATION_SCALE = 40.0     # Amplificação padrão para visualização
    MIN_ELEMENT_LENGTH = 1e-6    # Comprimento mínimo do elemento
    EQUILIBRIUM_TOLERANCE = 1e-6 # Tolerância para verificação de equilíbrio
    
    def __init__(self):
        self.nodes: List[Node] = []
        self.elements: List[Element] = []
        self.constraints: List[Constraint] = []
        self.loads: List[Load] = []
        self.materials = dict(self.DEFAULT_MATERIALS)
        self.results: Optional[AnalysisResults] = None
        
    def add_node(self, x: float, y: float) -> int:
        """Adiciona um nó à estrutura"""
        node_id = len(self.nodes)
        self.nodes.append(Node(node_id, float(x), float(y)))
        return node_id
    
    def add_element(self, node_i: int, node_j: int, 
                   material_name: str = 'Aço', 
                   area: float = 1e-4) -> int:
        """Adiciona um elemento de treliça"""
        # Validação dos nós
        if node_i >= len(self.nodes) or node_j >= len(self.nodes):
            raise ValueError("IDs de nós inválidos")
        
        if node_i == node_j:
            raise ValueError("Nós inicial e final não podem ser iguais")
        
        # Obtém material
        if material_name not in self.materials:
            material_name = 'Aço'
        
        # Obtém coordenadas dos nós
        n1 = self.nodes[node_i]
        n2 = self.nodes[node_j]
        
        # Calcula propriedades geométricas
        dx = n2.x - n1.x
        dy = n2.y - n1.y
        length = np.sqrt(dx**2 + dy**2)
        
        if length < self.MIN_ELEMENT_LENGTH:
            raise ValueError(f"Comprimento do elemento muito pequeno: {length:.2e} m")
        
        angle = np.arctan2(dy, dx)
        
        # Cria elemento
        element_id = len(self.elements)
        element = Element(
            id=element_id,
            node_i=node_i,
            node_j=node_j,
            material=material_name,
            area=float(area),
            length=length,
            angle=angle
        )
        
        self.elements.append(element)
        return element_id
    
    def add_constraint(self, node_id: int, constraint_type: str, angle: float = 0) -> None:
        """Adiciona uma condição de contorno"""
        if node_id >= len(self.nodes):
            raise ValueError("ID do nó inválido")
        
        # Normaliza o tipo de apoio (APENAS FIXO, MOVEL, ENGASTE)
        constraint_type = constraint_type.upper()
        if constraint_type == "ARTICULADO":
            constraint_type = "FIXO"  # Converte ARTICULADO para FIXO
        elif constraint_type == "ROTULA":
            constraint_type = "FIXO"  # Converte ROTULA para FIXO
        elif constraint_type not in ["FIXO", "MOVEL", "ENGASTE"]:
            constraint_type = "FIXO"  # Default
        
        constraint = Constraint(node_id, constraint_type, float(angle))
        
        # Remove constraint existente no mesmo nó
        self.constraints = [c for c in self.constraints if c.node_id != node_id]
        self.constraints.append(constraint)
    
    def add_load(self, node_id: int, fx: float = 0, fy: float = 0) -> None:
        """Adiciona uma carga nodal"""
        if node_id >= len(self.nodes):
            raise ValueError("ID do nó inválido")
        
        load = Load(node_id, float(fx), float(fy))
        
        # Remove carga existente no mesmo nó
        self.loads = [l for l in self.loads if l.node_id != node_id]
        self.loads.append(load)
    
    def _compute_element_stiffness_matrix(self, element: Element) -> np.ndarray:
        """Calcula a matriz de rigidez 4x4 do elemento em coordenadas globais"""
        material = self.materials[element.material]
        c = np.cos(element.angle)
        s = np.sin(element.angle)
        
        # Matriz de transformação
        T = np.array([
            [c, s, 0, 0],
            [0, 0, c, s]
        ])
        
        # Matriz de rigidez local (2x2)
        k_local = (material.E * element.area / element.length) * np.array([
            [1, -1],
            [-1, 1]
        ])
        
        # Transformação para coordenadas globais (4x4)
        k_global = T.T @ k_local @ T
        return k_global
    
    def _apply_constraints(self, K: np.ndarray, F: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Aplica condições de contorno usando o método de eliminação"""
        n_dof = K.shape[0]
        
        # Identifica DOFs restritos
        constrained_dofs = set()
        
        for constraint in self.constraints:
            node_id = constraint.node_id
            ctype = constraint.type
            angle_deg = constraint.angle
            
            if ctype == "FIXO":
                # Apoio fixo - restringe AMBAS as translações (X e Y)
                constrained_dofs.add(2 * node_id)      # X
                constrained_dofs.add(2 * node_id + 1)  # Y
                
            elif ctype == "MOVEL":
                # APOIO MÓVEL - RESTRINGE SOMENTE EM Y (vertical) para ângulo 0°
                # Para ângulo 0°: restringe apenas Y, libera X
                angle_rad = np.radians(angle_deg)
                
                if abs(angle_deg) < 1e-6:  # Ângulo 0° - apoio móvel vertical
                    # Restringe apenas Y (movimento vertical)
                    constrained_dofs.add(2 * node_id + 1)  # Y
                    # X permanece livre
                else:
                    # Para outros ângulos, restringe na direção perpendicular ao movimento
                    # Esta é uma implementação simplificada
                    constrained_dofs.add(2 * node_id + 1)  # Por padrão, restringe Y
                
            elif ctype == "ENGASTE":
                # Engaste - restringe translações e rotações
                constrained_dofs.add(2 * node_id)      # X
                constrained_dofs.add(2 * node_id + 1)  # Y
        
        # Converte para lista ordenada
        constrained_dofs = sorted(constrained_dofs)
        
        if not constrained_dofs:
            return K, F
        
        # Cria matriz reduzida
        free_dofs = [i for i in range(n_dof) if i not in constrained_dofs]
        n_free = len(free_dofs)
        
        if n_free == 0:
            raise ValueError("Todos os graus de liberdade estão restritos!")
        
        # Extrai submatriz para DOFs livres
        K_free = K[np.ix_(free_dofs, free_dofs)]
        F_free = F[free_dofs]
        
        return K_free, F_free, free_dofs, constrained_dofs
    
    def analyze(self) -> AnalysisResults:
        """Executa análise estrutural completa"""
        try:
            # Verificações iniciais
            if len(self.nodes) < 2:
                raise ValueError("Número insuficiente de nós (mínimo: 2)")
            
            if len(self.elements) < 1:
                raise ValueError("Número insuficiente de elementos (mínimo: 1)")
            
            # Dimensões do problema
            n_nodes = len(self.nodes)
            n_elements = len(self.elements)
            n_dof = 2 * n_nodes
            
            # Inicializa matriz global e vetor de forças
            K_global = np.zeros((n_dof, n_dof))
            F_global = np.zeros(n_dof)
            
            # Montagem da matriz de rigidez global
            for element in self.elements:
                # Matriz de rigidez do elemento
                k_elem = self._compute_element_stiffness_matrix(element)
                
                # Índices dos graus de liberdade
                dofs = [
                    2 * element.node_i,
                    2 * element.node_i + 1,
                    2 * element.node_j,
                    2 * element.node_j + 1
                ]
                
                # Adiciona contribuição à matriz global
                for i, dof_i in enumerate(dofs):
                    for j, dof_j in enumerate(dofs):
                        K_global[dof_i, dof_j] += k_elem[i, j]
            
            # Aplica cargas (convertendo kN para N)
            for load in self.loads:
                idx = 2 * load.node_id
                if idx < n_dof:
                    F_global[idx] += load.fx * 1000
                    F_global[idx + 1] += load.fy * 1000
            
            # Aplica condições de contorno
            K_mod, F_mod, free_dofs, constrained_dofs = self._apply_constraints(K_global, F_global)
            
            # Verifica estabilidade da estrutura
            if len(free_dofs) == 0:
                raise ValueError("Todos os graus de liberdade estão restritos!")
            
            if len(constrained_dofs) < 3:
                print(f"Aviso: Apenas {len(constrained_dofs)} DOFs restritos. Pode haver instabilidade.")
            
            # Resolve sistema linear
            try:
                U_free = la.solve(K_mod, F_mod)
            except la.LinAlgError as e:
                raise ValueError(
                    f"Matriz singular ou mal condicionada: {str(e)}\n"
                    "Verifique: 1) Restrições suficientes, "
                    "2) Elementos com comprimento zero, "
                    "3) Conectividade adequada"
                )
            
            # Reconstrói vetor completo de deslocamentos
            U = np.zeros(n_dof)
            for i, dof in enumerate(free_dofs):
                U[dof] = U_free[i]
            
            # Extrai deslocamentos
            displacements = np.zeros((n_nodes, 2))
            for i in range(n_nodes):
                displacements[i, 0] = U[2*i]
                displacements[i, 1] = U[2*i+1]
            
            # Calcula forças axiais e tensões
            forces_axial = np.zeros(n_elements)
            stresses = np.zeros(n_elements)
            
            for idx, element in enumerate(self.elements):
                n1 = self.nodes[element.node_i]
                n2 = self.nodes[element.node_j]
                
                # Deslocamentos dos nós
                u1 = U[2*element.node_i]
                v1 = U[2*element.node_i + 1]
                u2 = U[2*element.node_j]
                v2 = U[2*element.node_j + 1]
                
                # Deformação axial
                c = np.cos(element.angle)
                s = np.sin(element.angle)
                epsilon = c * (u2 - u1) + s * (v2 - v1)
                
                # Força axial e tensão
                material = self.materials[element.material]
                force = material.E * element.area * epsilon / element.length
                stress = force / element.area if element.area > 0 else 0
                
                forces_axial[idx] = force / 1000  # Converte para kN
                stresses[idx] = stress
            
            # Calcula reações de apoio
            reactions = {}
            for constraint in self.constraints:
                node_id = constraint.node_id
                
                # Calcula força interna nos DOFs restritos
                dof_x = 2 * node_id
                dof_y = 2 * node_id + 1
                
                if dof_x in constrained_dofs:
                    # Calcula reação em X
                    Rx = np.dot(K_global[dof_x, :], U) / 1000  # kN
                    # Força aplicada no nó
                    load_x = sum(l.fx for l in self.loads if l.node_id == node_id)
                    # Reação final
                    Rx_final = Rx - load_x
                    
                    if node_id not in reactions:
                        reactions[node_id] = {'Fx': 0, 'Fy': 0}
                    reactions[node_id]['Fx'] = Rx_final
                
                if dof_y in constrained_dofs:
                    # Calcula reação em Y
                    Ry = np.dot(K_global[dof_y, :], U) / 1000  # kN
                    # Força aplicada no nó
                    load_y = sum(l.fy for l in self.loads if l.node_id == node_id)
                    # Reação final
                    Ry_final = Ry - load_y
                    
                    if node_id not in reactions:
                        reactions[node_id] = {'Fx': 0, 'Fy': 0}
                    reactions[node_id]['Fy'] = Ry_final
            
            # Verificação de equilíbrio
            sum_Fx = sum(load.fx for load in self.loads)
            sum_Fy = sum(load.fy for load in self.loads)
            sum_Rx = sum(r['Fx'] for r in reactions.values())
            sum_Ry = sum(r['Fy'] for r in reactions.values())
            
            equilibrium_error_x = abs(sum_Fx + sum_Rx)
            equilibrium_error_y = abs(sum_Fy + sum_Ry)
            
            if equilibrium_error_x > self.EQUILIBRIUM_TOLERANCE or equilibrium_error_y > self.EQUILIBRIUM_TOLERANCE:
                print(f"Aviso: Pequeno desequilíbrio detectado: "
                      f"ΔFx={equilibrium_error_x:.2e} kN, ΔFy={equilibrium_error_y:.2e} kN")
            
            # Cria resultados
            self.results = AnalysisResults(
                displacements=displacements,
                forces_axial=forces_axial,
                stresses=stresses,
                reactions=reactions,
                success=True
            )
            
            return self.results
            
        except Exception as e:
            error_msg = str(e)
            self.results = AnalysisResults(
                displacements=np.array([]),
                forces_axial=np.array([]),
                stresses=np.array([]),
                reactions={},
                success=False,
                error_message=error_msg
            )
            raise
    
    def get_summary(self) -> Dict[str, Any]:
        """Retorna um resumo dos resultados"""
        if not self.results or not self.results.success:
            return {}
        
        # Valores máximos
        if len(self.results.displacements) > 0:
            max_disp = np.max(np.linalg.norm(self.results.displacements, axis=1))
        else:
            max_disp = 0
            
        if len(self.results.forces_axial) > 0:
            max_force = np.max(np.abs(self.results.forces_axial))
        else:
            max_force = 0
            
        if len(self.results.stresses) > 0:
            max_stress = np.max(np.abs(self.results.stresses))
        else:
            max_stress = 0
        
        # Verificação de segurança
        safety_factors = []
        for idx, element in enumerate(self.elements):
            if idx < len(self.results.stresses):
                material = self.materials[element.material]
                if material.yield_strength and self.results.stresses[idx] != 0:
                    sf = abs(material.yield_strength / self.results.stresses[idx])
                    safety_factors.append(sf)
        
        avg_safety_factor = np.mean(safety_factors) if safety_factors else float('inf')
        
        return {
            'n_nodes': len(self.nodes),
            'n_elements': len(self.elements),
            'n_constraints': len(self.constraints),
            'n_loads': len(self.loads),
            'max_displacement_mm': max_disp * 1000,
            'max_force_kN': max_force,
            'max_stress_MPa': max_stress / 1e6,
            'avg_safety_factor': avg_safety_factor,
            'analysis_success': True
        }
    
    def export_to_excel(self, filename: str) -> None:
        """Exporta todos os dados para um arquivo Excel formatado"""
        try:
            workbook = openpyxl.Workbook()
            
            # Configurações de estilo
            header_fill = PatternFill(start_color="2E86AB", end_color="2E86AB", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)
            center_align = Alignment(horizontal="center", vertical="center")
            border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
            
            # ======================== DADOS DA ESTRUTURA ========================
            ws1 = workbook.active
            ws1.title = "Dados da Estrutura"
            
            # Informações gerais
            ws1.append(["RELATÓRIO DE ANÁLISE ESTRUTURAL DE TRELIÇA"])
            ws1.append(["Data:", datetime.now().strftime("%d/%m/%Y %H:%M:%S")])
            ws1.append([])
            
            # Resumo
            summary = self.get_summary()
            if summary:
                ws1.append(["RESUMO DA ANÁLISE"])
                ws1.append(["Número de nós:", summary['n_nodes']])
                ws1.append(["Número de elementos:", summary['n_elements']])
                ws1.append(["Número de apoios:", summary['n_constraints']])
                ws1.append(["Número de cargas:", summary['n_loads']])
                ws1.append(["Deslocamento máximo (mm):", f"{summary['max_displacement_mm']:.4f}"])
                ws1.append(["Força axial máxima (kN):", f"{summary['max_force_kN']:.4f}"])
                ws1.append(["Tensão máxima (MPa):", f"{summary['max_stress_MPa']:.4f}"])
                ws1.append(["Fator de segurança médio:", f"{summary['avg_safety_factor']:.2f}"])
            
            ws1.append([])
            ws1.append([])
            
            # ======================== NÓS ========================
            ws1.append(["COORDENADAS DOS NÓS"])
            ws1.append(["ID", "X (m)", "Y (m)"])
            
            for node in self.nodes:
                ws1.append([f"N{node.id}", f"{node.x:.3f}", f"{node.y:.3f}"])
            
            ws1.append([])
            ws1.append([])
            
            # ======================== ELEMENTOS ========================
            ws1.append(["PROPRIEDADES DOS ELEMENTOS"])
            ws1.append(["ID", "Nó Inicial", "Nó Final", "Material", "Área (cm²)", "Comprimento (m)", "Ângulo (°)"])
            
            for element in self.elements:
                ws1.append([
                    f"E{element.id}",
                    f"N{element.node_i}",
                    f"N{element.node_j}",
                    element.material,
                    f"{element.area * 10000:.2f}",  # Converte m² para cm²
                    f"{element.length:.3f}",
                    f"{np.degrees(element.angle):.1f}"
                ])
            
            # ======================== MATERIAIS ========================
            ws2 = workbook.create_sheet("Materiais")
            ws2.append(["PROPRIEDADES DOS MATERIAIS"])
            ws2.append(["Nome", "E (GPa)", "Densidade (kg/m³)", "Tensão de Escoamento (MPa)", "Cor"])
            
            for material in self.materials.values():
                ws2.append([
                    material.name,
                    f"{material.E / 1e9:.0f}",
                    f"{material.density:.0f}",
                    f"{material.yield_strength / 1e6:.0f}" if material.yield_strength else "-",
                    material.color
                ])
            
            # ======================== APOIOS ========================
            ws3 = workbook.create_sheet("Apoios")
            ws3.append(["CONDIÇÕES DE CONTORNO"])
            ws3.append(["Nó", "Tipo", "Ângulo (°)"])
            
            for constraint in self.constraints:
                ws3.append([f"N{constraint.node_id}", constraint.type, f"{constraint.angle:.1f}"])
            
            # ======================== CARGAS ========================
            ws4 = workbook.create_sheet("Cargas")
            ws4.append(["CARGAS APLICADAS"])
            ws4.append(["Nó", "Fx (kN)", "Fy (kN)", "Resultante (kN)"])
            
            for load in self.loads:
                resultante = np.sqrt(load.fx**2 + load.fy**2)
                ws4.append([f"N{load.node_id}", f"{load.fx:.2f}", f"{load.fy:.2f}", f"{resultante:.2f}"])
            
            # ======================== RESULTADOS ========================
            if self.results and self.results.success:
                ws5 = workbook.create_sheet("Resultados")
                
                # Deslocamentos
                ws5.append(["DESLOCAMENTOS NODAIS"])
                ws5.append(["Nó", "Ux (mm)", "Uy (mm)", "Total (mm)"])
                
                for i, (ux, uy) in enumerate(self.results.displacements):
                    ux_mm = ux * 1000
                    uy_mm = uy * 1000
                    total_mm = np.sqrt(ux_mm**2 + uy_mm**2)
                    ws5.append([f"N{i}", f"{ux_mm:.4f}", f"{uy_mm:.4f}", f"{total_mm:.4f}"])
                
                ws5.append([])
                
                # Esforços e tensões
                ws5.append(["ESFORÇOS E TENSÕES"])
                ws5.append(["Elemento", "Força Axial (kN)", "Tensão (MPa)", "Estado"])
                
                for i in range(len(self.elements)):
                    if i < len(self.results.forces_axial):
                        force = self.results.forces_axial[i]
                        stress = self.results.stresses[i] / 1e6 if i < len(self.results.stresses) else 0
                        
                        if abs(force) < 1e-3:
                            estado = "NULO"
                        elif force > 0:
                            estado = "TRAÇÃO"
                        else:
                            estado = "COMPRESSÃO"
                        
                        ws5.append([f"E{i}", f"{force:+.3f}", f"{stress:+.3f}", estado])
                
                ws5.append([])
                
                # Reações
                if self.results.reactions:
                    ws5.append(["REAÇÕES DE APOIO (kN)"])
                    ws5.append(["Nó", "Rx (kN)", "Ry (kN)", "Resultante (kN)"])
                    
                    for node_id, reaction in self.results.reactions.items():
                        Rx = reaction.get('Fx', 0)
                        Ry = reaction.get('Fy', 0)
                        resultante = np.sqrt(Rx**2 + Ry**2)
                        ws5.append([f"N{node_id}", f"{Rx:+.3f}", f"{Ry:+.3f}", f"{resultante:.3f}"])
            
            # ======================== FORMATAR CÉLULAS ========================
            sheets = [ws1, ws2, ws3, ws4]
            if self.results and self.results.success:
                sheets.append(ws5)
            
            for ws in sheets:
                # Ajustar largura das colunas
                for column in ws.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    for cell in column:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 30)
                    ws.column_dimensions[column_letter].width = adjusted_width
                
                # Aplicar formatação aos cabeçalhos
                for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
                    for cell in row:
                        if cell.row == 1 or (cell.row == 3 and ws.title == "Dados da Estrutura"):
                            cell.fill = header_fill
                            cell.font = header_font
                            cell.alignment = center_align
                        cell.border = border
            
            # Salvar arquivo
            workbook.save(filename)
            return True
            
        except Exception as e:
            print(f"Erro ao exportar para Excel: {str(e)}")
            return False
    
    def save_model(self, filename: str) -> None:
        """Salva o modelo em arquivo JSON"""
        model_data = {
            'metadata': {
                'version': '2.0',
                'timestamp': datetime.now().isoformat(),
                'description': 'Modelo de treliça 2D - Análise Matricial'
            },
            'nodes': [(n.x, n.y) for n in self.nodes],
            'elements': [asdict(e) for e in self.elements],
            'constraints': [asdict(c) for c in self.constraints],
            'loads': [asdict(l) for l in self.loads],
            'materials': {k: asdict(v) for k, v in self.materials.items()},
            'results': {
                'displacements': self.results.displacements.tolist() if self.results else None,
                'forces_axial': self.results.forces_axial.tolist() if self.results else None,
                'stresses': self.results.stresses.tolist() if self.results else None,
                'reactions': self.results.reactions if self.results else None,
                'success': self.results.success if self.results else False
            }
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(model_data, f, indent=2, ensure_ascii=False)
    
    def load_model(self, filename: str) -> None:
        """Carrega modelo de arquivo JSON"""
        with open(filename, 'r', encoding='utf-8') as f:
            model_data = json.load(f)
        
        # Limpa dados atuais
        self.__init__()
        
        # Carrega nós
        for x, y in model_data['nodes']:
            self.add_node(x, y)
        
        # Carrega elementos
        for elem_data in model_data['elements']:
            self.add_element(
                node_i=elem_data['node_i'],
                node_j=elem_data['node_j'],
                material_name=elem_data['material'],
                area=elem_data['area']
            )
        
        # Carrega restrições
        for const_data in model_data['constraints']:
            self.add_constraint(
                node_id=const_data['node_id'],
                constraint_type=const_data['type'],
                angle=const_data['angle']
            )
        
        # Carrega cargas
        for load_data in model_data['loads']:
            self.add_load(
                node_id=load_data['node_id'],
                fx=load_data['fx'],
                fy=load_data['fy']
            )
        
        # Carrega resultados se existirem
        if model_data.get('results') and model_data['results']['success']:
            results = model_data['results']
            self.results = AnalysisResults(
                displacements=np.array(results['displacements']),
                forces_axial=np.array(results['forces_axial']),
                stresses=np.array(results['stresses']),
                reactions=results['reactions'],
                success=True
            )

# ============================================================================
# VISUALIZAÇÃO GRÁFICA
# ============================================================================

class StructureVisualizer:
    """Gerencia a visualização gráfica da estrutura e resultados"""
    
    def __init__(self, analyzer: StructuralAnalyzer):
        self.analyzer = analyzer
        
    def plot_structure(self, ax, show_node_ids=True, show_element_ids=True):
        """Plota a estrutura não deformada"""
        ax.clear()
        ax.set_facecolor('#f8f9fa')
        ax.grid(True, alpha=0.3, linestyle='--', color='gray')
        
        if not self.analyzer.nodes:
            ax.text(0.5, 0.5, 'Adicione nós para começar', 
                   transform=ax.transAxes, ha='center', va='center',
                   fontsize=12, style='italic', color='gray')
            return
        
        # Plota elementos
        for element in self.analyzer.elements:
            n1 = self.analyzer.nodes[element.node_i]
            n2 = self.analyzer.nodes[element.node_j]
            
            material = self.analyzer.materials[element.material]
            line, = ax.plot([n1.x, n2.x], [n1.y, n2.y], 
                          color=material.color, linewidth=2.5, zorder=1)
            
            # Adiciona etiqueta do elemento
            if show_element_ids:
                mid_x = (n1.x + n2.x) / 2
                mid_y = (n1.y + n2.y) / 2
                # Desloca um pouco a etiqueta para não sobrepor
                offset_x = 0.05 * np.cos(element.angle + np.pi/2)
                offset_y = 0.05 * np.sin(element.angle + np.pi/2)
                ax.text(mid_x + offset_x, mid_y + offset_y, f"E{element.id}", 
                       fontsize=8, ha='center', va='center',
                       bbox=dict(boxstyle="round,pad=0.2", facecolor="white", 
                               alpha=0.9, edgecolor='lightgray'))
        
        # Plota nós
        for node in self.analyzer.nodes:
            ax.scatter(node.x, node.y, s=80, color='#2E86AB', zorder=2,
                      edgecolors='white', linewidth=2)
            
            if show_node_ids:
                ax.text(node.x + 0.05, node.y + 0.05, f"{node.id}", 
                       fontsize=9, ha='left', va='bottom',
                       bbox=dict(boxstyle="round,pad=0.2", facecolor="white", 
                               alpha=0.9, edgecolor='lightgray'))
        
        # Plota apoios (APENAS FIXO, MOVEL, ENGASTE)
        self._plot_constraints(ax)
        
        # Plota cargas
        self._plot_loads(ax)
        
        # Configurações do gráfico
        self._set_plot_limits(ax)
        ax.set_xlabel("X (m)", fontweight='bold')
        ax.set_ylabel("Y (m)", fontweight='bold')
        ax.set_aspect('equal', adjustable='box')
        ax.set_title("ESTRUTURA ORIGINAL", fontsize=14, fontweight='bold', pad=20)
    
    def plot_deformed_structure(self, ax, scale_factor=1.0, show_displacements=True):
        """Plota a estrutura deformada"""
        if not self.analyzer.results or not self.analyzer.results.success:
            ax.clear()
            ax.set_facecolor('#f8f9fa')
            ax.text(0.5, 0.5, 'Execute uma análise para ver a deformada', 
                   transform=ax.transAxes, ha='center', va='center',
                   fontsize=12, style='italic', color='gray')
            ax.set_title("ESTRUTURA DEFORMADA", fontsize=14, fontweight='bold', pad=20)
            return
        
        ax.clear()
        ax.set_facecolor('#f8f9fa')
        ax.grid(True, alpha=0.3, linestyle='--', color='gray')
        
        # Deslocamentos amplificados
        displacements = self.analyzer.results.displacements
        scale = StructuralAnalyzer.DEFORMATION_SCALE * scale_factor
        displacements_scaled = displacements * scale
        
        # Coordenadas deformadas
        coords_original = np.array([(n.x, n.y) for n in self.analyzer.nodes])
        coords_deformed = coords_original + displacements_scaled
        
        # Plota estrutura original (tracejada cinza claro)
        for element in self.analyzer.elements:
            n1 = coords_original[element.node_i]
            n2 = coords_original[element.node_j]
            ax.plot([n1[0], n2[0]], [n1[1], n2[1]], 
                   color='#CCCCCC', linestyle='--', linewidth=1, alpha=0.7, zorder=1)
        
        # Encontra força máxima para normalização
        if len(self.analyzer.results.forces_axial) > 0:
            max_force = np.max(np.abs(self.analyzer.results.forces_axial))
            if max_force == 0:
                max_force = 1.0
        else:
            max_force = 1.0
        
        # Plota estrutura deformada com cores baseadas nos esforços
        for idx, element in enumerate(self.analyzer.elements):
            n1 = coords_deformed[element.node_i]
            n2 = coords_deformed[element.node_j]
            
            # Cor baseada no sinal da força
            if idx < len(self.analyzer.results.forces_axial):
                force = self.analyzer.results.forces_axial[idx]
                # Normaliza a força para escala de cores
                force_norm = abs(force) / max_force
                
                if force > 1e-3:  # Tração
                    # Vermelho para tração (mais forte para maior tração)
                    color = (1.0, 0.2, 0.2, 0.7 + 0.3 * force_norm)
                elif force < -1e-3:  # Compressão
                    # Azul para compressão (mais forte para maior compressão)
                    color = (0.2, 0.2, 1.0, 0.7 + 0.3 * force_norm)
                else:  # Nulo ou muito pequeno
                    color = (0.5, 0.5, 0.5, 0.5)  # Cinza
                
                # Espessura proporcional à magnitude
                linewidth = 1.5 + 3.0 * force_norm
            else:
                color = '#2E86AB'
                linewidth = 2.0
            
            ax.plot([n1[0], n2[0]], [n1[1], n2[1]], 
                   color=color, linewidth=linewidth, zorder=2, solid_capstyle='round')
        
        # Plota nós deformados
        for i, (x, y) in enumerate(coords_deformed):
            ax.scatter(x, y, s=60, color='red', zorder=3,
                      edgecolors='white', linewidth=1.5, alpha=0.8)
            
            # Mostra valores de deslocamento se solicitado
            if show_displacements:
                ux_mm = displacements[i, 0] * 1000  # mm
                uy_mm = displacements[i, 1] * 1000  # mm
                total_mm = np.sqrt(ux_mm**2 + uy_mm**2)
                
                # Posiciona a etiqueta de forma inteligente
                offset_x = 0.1 if ux_mm >= 0 else -0.3
                offset_y = 0.1 if uy_mm >= 0 else -0.2
                
                info_text = f"N{i}\nUx={ux_mm:+.2f} mm\nUy={uy_mm:+.2f} mm\nTotal={total_mm:.2f} mm"
                ax.text(x + offset_x, y + offset_y, info_text, fontsize=8,
                       bbox=dict(boxstyle="round,pad=0.3", facecolor="white", 
                               alpha=0.9, edgecolor='lightgray'))
        
        # Plota apoios na posição deformada
        self._plot_constraints(ax, coords=coords_deformed)
        
        # Configurações do gráfico
        self._set_plot_limits(ax, coords=np.vstack([coords_original, coords_deformed]))
        ax.set_xlabel("X (m)", fontweight='bold')
        ax.set_ylabel("Y (m)", fontweight='bold')
        ax.set_aspect('equal', adjustable='box')
        
        total_scale = StructuralAnalyzer.DEFORMATION_SCALE * scale_factor
        ax.set_title(f"ESTRUTURA DEFORMADA (Amplificação: {total_scale:.1f}x)", 
                    fontsize=14, fontweight='bold', pad=20)
        
        # Legenda
        legend_elements = [
            Patch(facecolor='red', edgecolor='black', alpha=0.7, label='TRAÇÃO'),
            Patch(facecolor='blue', edgecolor='black', alpha=0.7, label='COMPRESSÃO'),
            Patch(facecolor='#CCCCCC', edgecolor='black', linestyle='--', label='ORIGINAL')
        ]
        ax.legend(handles=legend_elements, loc='upper right', fontsize=9, framealpha=0.9)
    
    def _plot_constraints(self, ax, coords=None):
        """Plota as condições de contorno - APENAS FIXO, MOVEL e ENGASTE
           IMPLEMENTAÇÃO CORRIGIDA:
           - FIXO: Triângulo + base retangular hachurada (triângulo para CIMA) - RETÂNGULO MAIOR
           - MÓVEL: Triângulo base retangular + 3 roletes + setas verdes - BOLINHAS MAIORES
           - ENGASTE: Parede hachurada RETANGULAR com maior lado na BASE + parafusos/chumbadores
        """
        if coords is None:
            coords = np.array([(n.x, n.y) for n in self.analyzer.nodes])
        
        for constraint in self.analyzer.constraints:
            if constraint.node_id >= len(coords):
                continue
            
            x, y = coords[constraint.node_id]
            ctype = constraint.type
            angle = constraint.angle
            
            # Tamanho baseado na escala do gráfico - AUMENTADO
            scale = self._get_scale_factor(ax)
            base_size = 0.45 * scale  # AUMENTADO de 0.3 para 0.45
            line_width = 1.5
            
            # ==================== APOIO FIXO ====================
            if ctype == "FIXO":
                # --- TRIÂNGULO APONTANDO PARA CIMA ---
                triangle = Polygon(
                    [(x - base_size*1.2, y),          # Base esquerda (no nó)
                     (x + base_size*1.2, y),          # Base direita (no nó)
                     (x, y + base_size*2.0)],         # Ápice para CIMA (AUMENTADO)
                    facecolor="#AAAAAA", edgecolor="black", linewidth=line_width,
                    hatch="///", alpha=0.9, zorder=4
                )
                ax.add_patch(triangle)
                
                # Contorno do triângulo
                triangle_outline = Polygon(
                    [(x - base_size*1.2, y), 
                     (x + base_size*1.2, y), 
                     (x, y + base_size*2.0)],
                    facecolor="none", edgecolor="black", linewidth=line_width,
                    zorder=5
                )
                ax.add_patch(triangle_outline)
                
                # --- BASE RETANGULAR HACHURADA MAIOR ---
                base = Rectangle(
                    (x - base_size*1.8, y - base_size*0.4),  # MAIOR
                    base_size*3.6, base_size*0.4,            # MAIOR
                    facecolor="#555555", edgecolor="black", linewidth=line_width-0.5,
                    hatch="///", alpha=0.9, zorder=3
                )
                ax.add_patch(base)
                
                # Linha de base
                ax.plot([x - base_size*1.8, x + base_size*1.8], 
                       [y - base_size*0.4, y - base_size*0.4], 
                       'black', linewidth=line_width, zorder=3)
            
            # ==================== APOIO MÓVEL ====================
            elif ctype == "MOVEL":
                # --- TRIÂNGULO APONTANDO PARA CIMA ---
                triangle = Polygon(
                    [(x - base_size*1.2, y),          # Base esquerda (no nó)
                     (x + base_size*1.2, y),          # Base direita (no nó)
                     (x, y + base_size*1.8)],         # Ápice para CIMA (AUMENTADO)
                    facecolor="white", edgecolor="black", linewidth=line_width,
                    zorder=4
                )
                ax.add_patch(triangle)
                
                # --- BASE RETANGULAR (plataforma) MAIOR ---
                base = Rectangle(
                    (x - base_size*1.8, y - base_size*0.3),  # MAIOR
                    base_size*3.6, base_size*0.3,            # MAIOR
                    facecolor="#888888", edgecolor="black", linewidth=line_width-0.5,
                    zorder=3
                )
                ax.add_patch(base)
                
                # --- 3 ROLETES MAIORES ---
                roll_size = base_size * 0.18  # AUMENTADO de 0.12 para 0.18
                for i, dx in enumerate([-base_size*0.9, 0, base_size*0.9]):  # MAIOR ESPAÇAMENTO
                    # Círculo do rolete MAIOR
                    circle = Circle(
                        (x + dx, y - base_size*0.4), roll_size,  # MAIS PARA BAIXO
                        facecolor="white", edgecolor="black", linewidth=line_width-0.5,
                        zorder=4
                    )
                    ax.add_patch(circle)
                    
                    # Eixo central do rolete
                    ax.plot([x + dx - roll_size*0.7, x + dx + roll_size*0.7], 
                           [y - base_size*0.4, y - base_size*0.4], 
                           'black', linewidth=1.2, zorder=5)  # LINHA MAIS GROSSA
                
                # --- SETAS VERDES INDICANDO MOVIMENTO ---
                if abs(angle) < 1e-6:
                    # Setas horizontais indicando movimento permitido - MAIORES
                    arrow_size = base_size * 0.6  # AUMENTADO
                    
                    # Seta para esquerda (verde) - MAIOR
                    ax.arrow(x - base_size*2.0, y - base_size*0.7, -arrow_size, 0, 
                            head_width=arrow_size*0.6, head_length=arrow_size*0.4,
                            fc='green', ec='green', linewidth=2.5, zorder=5)
                    
                    # Seta para direita (verde) - MAIOR
                    ax.arrow(x + base_size*2.0, y - base_size*0.7, arrow_size, 0, 
                            head_width=arrow_size*0.6, head_length=arrow_size*0.4,
                            fc='green', ec='green', linewidth=2.5, zorder=5)
            
            # ==================== ENGASTE ====================
            elif ctype == "ENGASTE":
                # --- ENGASTE RETANGULAR HORIZONTAL MAIOR ---
                base_width = base_size * 3.0      # MAIOR
                base_height = base_size * 1.0     # MAIOR
                
                # Retângulo hachurado (parede/concreto) - DEITADO
                wall = Rectangle(
                    (x - base_width/2, y - base_height),  # Inferior esquerdo
                    base_width, base_height,
                    facecolor="#CCCCCC", edgecolor="black",
                    hatch="///", linewidth=line_width,
                    alpha=0.9, zorder=3
                )
                ax.add_patch(wall)
                
                # Contorno do retângulo
                wall_outline = Rectangle(
                    (x - base_width/2, y - base_height),
                    base_width, base_height,
                    facecolor="none", edgecolor="black", linewidth=line_width,
                    zorder=4
                )
                ax.add_patch(wall_outline)
                
                # --- CHUMBADORES/PARAFUSOS MAIORES ---
                chumbador_size = base_size * 0.2  # MAIOR
                
                for i, dx in enumerate([-base_width*0.3, 0, base_width*0.3]):
                    # Círculo do chumbador MAIOR
                    bolt = Circle(
                        (x + dx, y - base_height/2), chumbador_size,
                        facecolor="#555555", edgecolor="black", linewidth=1.2,
                        zorder=5
                    )
                    ax.add_patch(bolt)
                    
                    # Detalhe da cruz do parafuso - MAIS VISÍVEL
                    ax.plot([x + dx - chumbador_size*0.8, x + dx + chumbador_size*0.8], 
                           [y - base_height/2, y - base_height/2], 
                           'white', linewidth=1.5, zorder=6)
                    ax.plot([x + dx, x + dx], 
                           [y - base_height/2 - chumbador_size*0.8, y - base_height/2 + chumbador_size*0.8], 
                           'white', linewidth=1.5, zorder=6)
                    
                    bolt_outline = Circle(
                        (x + dx, y - base_height/2), chumbador_size,
                        facecolor="none", edgecolor="black", linewidth=0.8,
                        zorder=7
                    )
                    ax.add_patch(bolt_outline)
                
                # Linha de conexão com a estrutura
                ax.plot([x, x], [y, y - base_height*0.15], 'black', 
                       linewidth=line_width+1, zorder=4)
    
    def _plot_loads(self, ax):
        """Plota as cargas aplicadas com setas melhoradas"""
        for load in self.analyzer.loads:
            if load.node_id >= len(self.analyzer.nodes):
                continue
            
            node = self.analyzer.nodes[load.node_id]
            x, y = node.x, node.y
            
            # Escala baseada na magnitude máxima
            all_loads = [(abs(l.fx), abs(l.fy)) for l in self.analyzer.loads]
            if all_loads:
                max_load = max(max(fx, fy) for fx, fy in all_loads)
            else:
                max_load = 1.0
            
            # Fator de escala para visualização
            scale_factor = self._get_scale_factor(ax)
            base_scale = 0.5 * scale_factor
            min_scale = 0.3 * scale_factor
            max_scale = 1.0 * scale_factor
            
            if abs(load.fx) > 0.01:
                # Seta horizontal
                magnitude = abs(load.fx) / max_load if max_load > 0 else 0
                scale = min_scale + (max_scale - min_scale) * magnitude
                dx = np.sign(load.fx) * scale
                
                # Cor baseada na direção
                if load.fx > 0:
                    color = '#FF4444'  # Vermelho para positiva (direita)
                else:
                    color = '#4444FF'  # Azul para negativa (esquerda)
                
                # Seta mais elegante
                arrow = FancyArrow(x, y, dx, 0, 
                                 width=scale*0.1, head_width=scale*0.3, 
                                 head_length=scale*0.2,
                                 fc=color, ec=color, linewidth=2, zorder=5)
                ax.add_patch(arrow)
                
                # Texto da força
                text_x = x + dx*1.3
                text_y = y + scale*0.15
                ax.text(text_x, text_y, f"{load.fx:+.2f} kN",
                       fontsize=8, color=color, fontweight='bold',
                       bbox=dict(boxstyle="round,pad=0.2", facecolor="white", 
                               alpha=0.9, edgecolor=color), zorder=6)
            
            if abs(load.fy) > 0.01:
                # Seta vertical
                magnitude = abs(load.fy) / max_load if max_load > 0 else 0
                scale = min_scale + (max_scale - min_scale) * magnitude
                dy = np.sign(load.fy) * scale
                
                # Cor baseada na direção
                if load.fy > 0:
                    color = '#FF4444'  # Vermelho para positiva (para cima)
                else:
                    color = '#4444FF'  # Azul para negativa (para baixo)
                
                # Seta mais elegante
                arrow = FancyArrow(x, y, 0, dy,
                                 width=scale*0.1, head_width=scale*0.3, 
                                 head_length=scale*0.2,
                                 fc=color, ec=color, linewidth=2, zorder=5)
                ax.add_patch(arrow)
                
                # Texto da força
                text_x = x + scale*0.15
                text_y = y + dy*1.3
                ax.text(text_x, text_y, f"{load.fy:+.2f} kN",
                       fontsize=8, color=color, fontweight='bold',
                       bbox=dict(boxstyle="round,pad=0.2", facecolor="white", 
                               alpha=0.9, edgecolor=color), zorder=6)
    
    def _get_scale_factor(self, ax):
        """Calcula fator de escala baseado nos limites do gráfico"""
        xlim = ax.get_xlim()
        ylim = ax.get_ylim()
        dx = xlim[1] - xlim[0]
        dy = ylim[1] - ylim[0]
        return min(dx, dy) * 0.1
    
    def _set_plot_limits(self, ax, coords=None):
        """Configura os limites do gráfico com margem adequada"""
        if coords is None:
            if not self.analyzer.nodes:
                ax.set_xlim(-2, 2)
                ax.set_ylim(-2, 2)
                return
            coords = np.array([(n.x, n.y) for n in self.analyzer.nodes])
        
        x_min, x_max = coords[:, 0].min(), coords[:, 0].max()
        y_min, y_max = coords[:, 1].min(), coords[:, 1].max()
        
        # Adiciona margem proporcional ao tamanho da estrutura
        dx = x_max - x_min
        dy = y_max - y_min
        
        if dx == 0:
            dx = 1.0
        if dy == 0:
            dy = 1.0
        
        margin_x = max(0.5, dx * 0.2)
        margin_y = max(0.5, dy * 0.2)
        
        ax.set_xlim(x_min - margin_x, x_max + margin_x)
        ax.set_ylim(y_min - margin_y, y_max + margin_y)

# ============================================================================
# INTERFACE GRÁFICA
# ============================================================================

class StructuralAnalysisApp:
    """Interface gráfica principal da aplicação"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🏗️ Análise Matricial de Treliças 2D")
        self.root.geometry("1600x900")
        
        # Configuração de estilo
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self._configure_styles()
        
        # Inicializa componentes
        self.analyzer = StructuralAnalyzer()
        self.visualizer = StructureVisualizer(self.analyzer)
        
        # Estado da aplicação
        self.selected_node = None
        self.bar_creation_mode = False
        self.current_material = 'Aço'
        self.current_area = 10.0  # cm²
        
        # Configura interface
        self._setup_interface()
        
        # Configurações iniciais
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _configure_styles(self):
        """Configura os estilos da interface"""
        colors = {
            'primary': '#007bff',
            'secondary': '#6c757d',
            'success': '#28a745',
            'danger': '#dc3545',
            'warning': '#ffc107',
            'info': '#17a2b8',
            'light': '#f8f9fa',
            'dark': '#343a40'
        }
        
        # Configuração base
        self.style.configure('TFrame', background=colors['light'])
        
        # Configuração de botões
        for name, color in colors.items():
            self.style.configure(f'{name.capitalize()}.TButton',
                               background=color,
                               foreground='white' if name not in ['light', 'warning'] else 'black',
                               font=('Arial', 9, 'bold'),
                               padding=6)
            
            # Efeito hover
            hover_color = self._adjust_color(color, -20)
            self.style.map(f'{name.capitalize()}.TButton',
                          background=[('active', hover_color)])
    
    def _adjust_color(self, hex_color, adjustment):
        """Ajusta o brilho de uma cor hex"""
        hex_color = hex_color.lstrip('#')
        rgb = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        adjusted = tuple(max(0, min(255, c + adjustment)) for c in rgb)
        return f'#{adjusted[0]:02x}{adjusted[1]:02x}{adjusted[2]:02x}'
    
    def _setup_interface(self):
        """Configura toda a interface gráfica"""
        # Cabeçalho
        self._setup_header()
        
        # Área principal com abas
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        # Cria abas
        self.tabs = {}
        tabs_config = [
            ("📐 Modelagem", self._setup_modeling_tab),
            ("🔩 Esforços", self._setup_results_tab),
            ("📏 Deformada", self._setup_deformation_tab),
            ("📊 Análise", self._setup_analysis_tab)  # RENOMEADO para Análise
        ]
        
        for tab_name, setup_func in tabs_config:
            tab = ttk.Frame(self.notebook)
            self.notebook.add(tab, text=tab_name)
            self.tabs[tab_name] = tab
            setup_func(tab)
        
        # Barra de status
        self.status_bar = ttk.Label(self.root, text="Pronto", relief=tk.SUNKEN, anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    def _setup_header(self):
        """Configura o cabeçalho da aplicação"""
        header_text = (
            "UNIVERSIDADE FEDERAL DE MATO GROSSO\n"
            "FACULDADE DE ARQUITETURA, ENGENHARIA E TECNOLOGIA\n"
            "CURSO DE GRADUAÇÃO EM ENGENHARIA CIVIL\n"
            "TRABALHO DE GRADUAÇÃO - ANÁLISE MATRICIAL DE TRELIÇA PLANA EM PYTHON\n"
            "GRADUANDO(A): VALDEMIR DE FRANÇA E SILVA\n"
            "ORIENTADOR(A): PROF. Dr. MILTON SOARES FILHO"
        )
        
        header_frame = ttk.Frame(self.root, padding=(10, 8))
        header_frame.pack(fill=tk.X)
        
        header_label = ttk.Label(
            header_frame,
            text=header_text,
            justify="center",
            font=("Arial", 9, "bold")
        )
        header_label.pack()
        
        ttk.Separator(self.root, orient='horizontal').pack(fill=tk.X, pady=(0, 8))
    
    def _setup_modeling_tab(self, parent):
        """Configura a aba de modelagem"""
        # Painel dividido
        paned = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)
        
        # Painel esquerdo - Controles
        left_panel = ttk.Frame(paned)
        paned.add(left_panel, weight=1)
        self._setup_modeling_controls(left_panel)
        
        # Painel direito - Visualização
        right_panel = ttk.Frame(paned)
        paned.add(right_panel, weight=2)
        
        # Gráfico de modelagem
        self.fig_model, self.ax_model = plt.subplots(figsize=(10, 8), facecolor='#f8f9fa')
        self.ax_model.set_facecolor('#f8f9fa')
        
        viz_frame = ttk.Frame(right_panel)
        viz_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.canvas_model = FigureCanvasTkAgg(self.fig_model, master=viz_frame)
        self.canvas_model.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.canvas_model.mpl_connect("button_press_event", self._on_canvas_click)
        
        # Controles da visualização
        ctrl_frame = ttk.Frame(viz_frame)
        ctrl_frame.pack(fill=tk.X, pady=(5, 0))
        
        ttk.Button(ctrl_frame, text="🔄 Atualizar Visualização", 
                  command=self._update_model_view, style='Primary.TButton').pack(side=tk.LEFT, padx=(0, 5))
    
    def _setup_modeling_controls(self, parent):
        """Configura os controles de modelagem"""
        # Container com scroll
        container = ttk.Frame(parent)
        container.pack(fill=tk.BOTH, expand=True)
        
        canvas = tk.Canvas(container, bg='#f8f9fa', highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        inner_frame = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner_frame, anchor="nw")
        
        inner_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        
        # Grupos de controles
        control_groups = [
            ("➕ Adicionar Nó", self._create_node_controls),
            ("🔗 Criar Elementos", self._create_element_controls),
            ("📌 Condições de Contorno", self._create_constraint_controls),
            ("⬇️ Cargas Aplicadas", self._create_load_controls),
            ("⚙️ Propriedades", self._create_property_controls),
            ("🧹 Gerenciamento", self._create_management_controls),
            ("🚀 Análise", self._create_analysis_controls)
        ]
        
        for group_name, create_func in control_groups:
            group_frame = ttk.LabelFrame(inner_frame, text=group_name, padding=10)
            group_frame.pack(fill=tk.X, pady=5, padx=5)
            create_func(group_frame)
    
    def _create_node_controls(self, parent):
        """Cria controles para adicionar nós"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # Coordenada X
        ttk.Label(frame, text="Coordenada X (m):").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.entry_x = ttk.Entry(frame, width=12)
        self.entry_x.grid(row=0, column=1, padx=(0, 10))
        self.entry_x.insert(0, "0.0")
        self.entry_x.bind('<Return>', lambda e: self._add_node_from_ui())
        
        # Coordenada Y
        ttk.Label(frame, text="Coordenada Y (m):").grid(row=1, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_y = ttk.Entry(frame, width=12)
        self.entry_y.grid(row=1, column=1, pady=(5, 0), padx=(0, 10))
        self.entry_y.insert(0, "0.0")
        self.entry_y.bind('<Return>', lambda e: self._add_node_from_ui())
        
        # Botão
        ttk.Button(parent, text="Adicionar Nó", 
                  command=self._add_node_from_ui, style='Primary.TButton').pack(fill=tk.X)
    
    def _create_element_controls(self, parent):
        """Cria controles para adicionar elementos"""
        # Botão para modo criação de barras
        self.btn_bar_mode = ttk.Button(
            parent, 
            text="🔗 Modo Criar Barra (Clique no gráfico)", 
            command=self._toggle_bar_mode,
            style='Info.TButton'
        )
        self.btn_bar_mode.pack(fill=tk.X, pady=(0, 10))
        
        # Propriedades do elemento
        prop_frame = ttk.Frame(parent)
        prop_frame.pack(fill=tk.X)
        
        # Material
        ttk.Label(prop_frame, text="Material:").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.combo_material = ttk.Combobox(
            prop_frame,
            values=list(self.analyzer.materials.keys()),
            state="readonly",
            width=15
        )
        self.combo_material.set(self.current_material)
        self.combo_material.grid(row=0, column=1, padx=(0, 5))
        self.combo_material.bind('<<ComboboxSelected>>', self._on_material_change)
        
        # Área da seção
        ttk.Label(prop_frame, text="Área (cm²):").grid(row=1, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_area = ttk.Entry(prop_frame, width=12)
        self.entry_area.grid(row=1, column=1, pady=(5, 0), padx=(0, 5))
        self.entry_area.insert(0, str(self.current_area))
        self.entry_area.bind('<KeyRelease>', self._on_area_change)
    
    def _create_constraint_controls(self, parent):
        """Cria controles para condições de contorno - APENAS FIXO, MOVEL, ENGASTE"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # Nó
        ttk.Label(frame, text="ID do Nó:").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.entry_constraint_node = ttk.Entry(frame, width=10)
        self.entry_constraint_node.grid(row=0, column=1, padx=(0, 10))
        
        # Tipo - APENAS FIXO, MOVEL, ENGASTE
        ttk.Label(frame, text="Tipo:").grid(row=1, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.combo_constraint_type = ttk.Combobox(
            frame,
            values=["FIXO", "MOVEL", "ENGASTE"],
            state="readonly",
            width=12
        )
        self.combo_constraint_type.set("FIXO")
        self.combo_constraint_type.grid(row=1, column=1, pady=(5, 0), padx=(0, 10))
        
        # Ângulo (apenas para apoio móvel)
        ttk.Label(frame, text="Ângulo (°):").grid(row=2, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_constraint_angle = ttk.Entry(frame, width=10)
        self.entry_constraint_angle.grid(row=2, column=1, pady=(5, 0), padx=(0, 10))
        self.entry_constraint_angle.insert(0, "0")
        
        # Botão
        ttk.Button(parent, text="Aplicar Condição de Contorno", 
                  command=self._add_constraint_from_ui, style='Primary.TButton').pack(fill=tk.X)
    
    def _create_load_controls(self, parent):
        """Cria controles para cargas"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # Nó
        ttk.Label(frame, text="ID do Nó:").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.entry_load_node = ttk.Entry(frame, width=10)
        self.entry_load_node.grid(row=0, column=1, padx=(0, 10))
        
        # Força X
        ttk.Label(frame, text="Força Fx (kN):").grid(row=1, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_fx = ttk.Entry(frame, width=10)
        self.entry_fx.grid(row=1, column=1, pady=(5, 0), padx=(0, 10))
        self.entry_fx.insert(0, "0.0")
        
        # Força Y
        ttk.Label(frame, text="Força Fy (kN):").grid(row=2, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_fy = ttk.Entry(frame, width=10)
        self.entry_fy.grid(row=2, column=1, pady=(5, 0), padx=(0, 10))
        self.entry_fy.insert(0, "0.0")
        
        # Botões
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, pady=(5, 0))
        
        ttk.Button(btn_frame, text="Aplicar Carga", 
                  command=self._add_load_from_ui, style='Primary.TButton').pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        
        ttk.Button(btn_frame, text="Remover Carga", 
                  command=self._remove_load_from_ui, style='Danger.TButton').pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
    
    def _create_property_controls(self, parent):
        """Cria controles de propriedades dos materiais"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # Módulo de elasticidade
        ttk.Label(frame, text="Módulo de Elasticidade (GPa):").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.entry_modulus = ttk.Entry(frame, width=12)
        self.entry_modulus.grid(row=0, column=1, padx=(0, 5))
        self.entry_modulus.insert(0, "210")
        
        # Escala de deformação
        ttk.Label(frame, text="Escala de Deformação:").grid(row=1, column=0, sticky='w', padx=(0, 5), pady=(5, 0))
        self.entry_deformation_scale = ttk.Entry(frame, width=12)
        self.entry_deformation_scale.grid(row=1, column=1, pady=(5, 0), padx=(0, 5))
        self.entry_deformation_scale.insert(0, "40.0")
        
        # Botão para atualizar propriedades
        ttk.Button(parent, text="Atualizar Propriedades", 
                  command=self._update_material_properties, style='Warning.TButton').pack(fill=tk.X, pady=(5, 0))
    
    def _create_management_controls(self, parent):
        """Cria controles de gerenciamento"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X)
        
        # Botão Limpar Tudo
        ttk.Button(frame, text="🗑️ LIMPAR TODO O MODELO", 
                  command=self._clear_all, style='Danger.TButton').pack(fill=tk.X, pady=2)
        
        ttk.Separator(frame, orient='horizontal').pack(fill=tk.X, pady=5)
        
        # Informações do modelo
        ttk.Label(frame, text="Informações do Modelo:", 
                 font=('Arial', 9, 'bold')).pack(anchor='w', pady=(5, 2))
        
        self.info_frame = ttk.Frame(frame)
        self.info_frame.pack(fill=tk.X, pady=2)
        
        self.label_nodes = ttk.Label(self.info_frame, text="Nós: 0")
        self.label_nodes.pack(anchor='w')
        
        self.label_elements = ttk.Label(self.info_frame, text="Elementos: 0")
        self.label_elements.pack(anchor='w')
        
        self.label_constraints = ttk.Label(self.info_frame, text="Apoios: 0")
        self.label_constraints.pack(anchor='w')
        
        self.label_loads = ttk.Label(self.info_frame, text="Cargas: 0")
        self.label_loads.pack(anchor='w')
        
        # Atualiza informações
        self._update_model_info()
    
    def _create_analysis_controls(self, parent):
        """Cria controles para execução da análise"""
        ttk.Button(parent, text="▶️ Executar Análise", 
                  command=self._run_analysis, style='Success.TButton').pack(fill=tk.X, pady=2)
        
        ttk.Button(parent, text="💾 Salvar Modelo", 
                  command=self._save_model, style='Info.TButton').pack(fill=tk.X, pady=2)
        
        ttk.Button(parent, text="📂 Carregar Modelo", 
                  command=self._load_model, style='Info.TButton').pack(fill=tk.X, pady=2)
        
        ttk.Button(parent, text="📊 Exportar para Excel", 
                  command=self._export_to_excel, style='Success.TButton').pack(fill=tk.X, pady=2)
    
    def _update_model_info(self):
        """Atualiza as informações do modelo na interface"""
        self.label_nodes.config(text=f"Nós: {len(self.analyzer.nodes)}")
        self.label_elements.config(text=f"Elementos: {len(self.analyzer.elements)}")
        self.label_constraints.config(text=f"Apoios: {len(self.analyzer.constraints)}")
        self.label_loads.config(text=f"Cargas: {len(self.analyzer.loads)}")
        
        # Agenda próxima atualização
        self.root.after(1000, self._update_model_info)
    
    def _setup_results_tab(self, parent):
        """Configura a aba de resultados (esforços)"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Gráfico de esforços
        self.fig_forces, self.ax_forces = plt.subplots(figsize=(10, 8), facecolor='#f8f9fa')
        self.ax_forces.set_facecolor('#f8f9fa')
        
        self.canvas_forces = FigureCanvasTkAgg(self.fig_forces, master=frame)
        self.canvas_forces.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # Controles
        ctrl_frame = ttk.Frame(frame)
        ctrl_frame.pack(fill=tk.X, pady=(5, 0))
        
        ttk.Button(ctrl_frame, text="Atualizar Diagrama", 
                  command=self._update_forces_view, style='Primary.TButton').pack(side=tk.LEFT)
        
        ttk.Button(ctrl_frame, text="Exportar Figura", 
                  command=lambda: self._export_figure(self.fig_forces), style='Info.TButton').pack(side=tk.RIGHT)
    
    def _setup_deformation_tab(self, parent):
        """Configura a aba de deformada"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Gráfico de deformada
        self.fig_deformed, self.ax_deformed = plt.subplots(figsize=(10, 8), facecolor='#f8f9fa')
        self.ax_deformed.set_facecolor('#f8f9fa')
        
        self.canvas_deformed = FigureCanvasTkAgg(self.fig_deformed, master=frame)
        self.canvas_deformed.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # Controles
        ctrl_frame = ttk.Frame(frame)
        ctrl_frame.pack(fill=tk.X, pady=(5, 0))
        
        # Controle de escala
        scale_frame = ttk.Frame(ctrl_frame)
        scale_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        ttk.Label(scale_frame, text="Escala da Deformada:").pack(side=tk.LEFT, padx=(0, 5))
        self.scale_var = tk.DoubleVar(value=1.0)
        self.scale_slider = ttk.Scale(
            scale_frame,
            from_=0.1,
            to=5.0,
            variable=self.scale_var,
            orient=tk.HORIZONTAL,
            command=lambda e: self._update_deformed_view()
        )
        self.scale_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.scale_label = ttk.Label(scale_frame, text="1.0x")
        self.scale_label.pack(side=tk.LEFT)
        
        # Botões
        ttk.Button(ctrl_frame, text="Atualizar Visualização", 
                  command=self._update_deformed_view, style='Primary.TButton').pack(side=tk.RIGHT, padx=(5, 0))
    
    def _setup_analysis_tab(self, parent):
        """Configura a aba de análise (NOVA)"""
        # Container principal
        main_frame = ttk.Frame(parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Botão Exportar (agora na aba análise)
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(btn_frame, text="📊 Exportar para Excel", 
                  command=self._export_to_excel, style='Success.TButton').pack(side=tk.RIGHT)
        
        # Área de texto para relatório (gerado automaticamente)
        text_frame = ttk.Frame(main_frame)
        text_frame.pack(fill=tk.BOTH, expand=True)
        
        self.text_report = tk.Text(text_frame, wrap=tk.WORD, font=('Consolas', 10))
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.text_report.yview)
        self.text_report.configure(yscrollcommand=scrollbar.set)
        
        self.text_report.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Botões adicionais
        btn_frame2 = ttk.Frame(main_frame)
        btn_frame2.pack(fill=tk.X, pady=(5, 0))
        
        ttk.Button(btn_frame2, text="Atualizar Relatório", 
                  command=self._generate_report, style='Info.TButton').pack(side=tk.LEFT)
        
        ttk.Button(btn_frame2, text="Exportar Relatório", 
                  command=self._export_report, style='Primary.TButton').pack(side=tk.RIGHT)
    
    # ============================================================================
    # MÉTODOS DE INTERAÇÃO
    # ============================================================================
    
    def _add_node_from_ui(self):
        """Adiciona nó a partir da interface"""
        try:
            x = float(self.entry_x.get())
            y = float(self.entry_y.get())
            
            node_id = self.analyzer.add_node(x, y)
            self._update_status(f"Nó {node_id} adicionado em ({x:.2f}, {y:.2f}) m")
            self._update_model_view()
            
        except ValueError:
            messagebox.showerror("Erro", "Coordenadas inválidas. Use números.")
    
    def _toggle_bar_mode(self):
        """Ativa/desativa o modo de criação de barras"""
        self.bar_creation_mode = not self.bar_creation_mode
        self.selected_node = None
        
        if self.bar_creation_mode:
            self.btn_bar_mode.configure(text="✅ Modo Ativo - Clique no 1º Nó", style='Success.TButton')
            self._update_status("Modo criar barra ativado. Clique no primeiro nó.")
        else:
            self.btn_bar_mode.configure(text="🔗 Modo Criar Barra (Clique no gráfico)", style='Info.TButton')
            self._update_status("Modo criar barra desativado.")
        
        self._update_model_view()
    
    def _on_canvas_click(self, event):
        """Manipula cliques no canvas"""
        if not self.bar_creation_mode or event.inaxes != self.ax_model:
            return
        
        x, y = event.xdata, event.ydata
        if x is None or y is None:
            return
        
        # Encontra nó mais próximo
        if self.analyzer.nodes:
            nodes_coords = np.array([(n.x, n.y) for n in self.analyzer.nodes])
            distances = np.linalg.norm(nodes_coords - [x, y], axis=1)
            closest_idx = np.argmin(distances)
            
            if distances[closest_idx] > 0.5:  # Tolerância aumentada
                messagebox.showinfo("Informação", 
                    f"Clique próximo a um nó existente ou adicione um novo nó em ({x:.2f}, {y:.2f})")
                return
            
            if self.selected_node is None:
                # Primeiro nó selecionado
                self.selected_node = closest_idx
                self._update_status(f"Nó {self.selected_node} selecionado. Clique no segundo nó.")
                self._update_model_view()
            else:
                # Cria elemento entre os nós selecionados
                try:
                    material = self.combo_material.get()
                    area_cm2 = float(self.entry_area.get())
                    area_m2 = area_cm2 * 1e-4
                    
                    element_id = self.analyzer.add_element(
                        self.selected_node, closest_idx, material, area_m2
                    )
                    
                    self._update_status(f"Elemento {element_id} criado entre nós {self.selected_node} e {closest_idx}")
                    self.selected_node = None
                    self._update_model_view()
                    
                except ValueError as e:
                    messagebox.showerror("Erro", str(e))
                except Exception as e:
                    messagebox.showerror("Erro", f"Erro ao criar elemento: {str(e)}")
    
    def _add_constraint_from_ui(self):
        """Adiciona condição de contorno a partir da interface"""
        try:
            node_id = int(self.entry_constraint_node.get())
            constraint_type = self.combo_constraint_type.get()
            angle = float(self.entry_constraint_angle.get())
            
            self.analyzer.add_constraint(node_id, constraint_type, angle)
            self._update_status(f"Condição de contorno {constraint_type} aplicada no nó {node_id}")
            self._update_model_view()
            
        except ValueError:
            messagebox.showerror("Erro", "Entradas inválidas.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))
    
    def _add_load_from_ui(self):
        """Adiciona carga a partir da interface"""
        try:
            node_id = int(self.entry_load_node.get())
            fx = float(self.entry_fx.get())
            fy = float(self.entry_fy.get())
            
            self.analyzer.add_load(node_id, fx, fy)
            self._update_status(f"Carga aplicada no nó {node_id}: Fx={fx:.2f} kN, Fy={fy:.2f} kN")
            self._update_model_view()
            
        except ValueError:
            messagebox.showerror("Erro", "Entradas inválidas.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))
    
    def _remove_load_from_ui(self):
        """Remove carga do nó especificado"""
        try:
            node_id = int(self.entry_load_node.get())
            
            # Remove carga existente
            self.analyzer.loads = [l for l in self.analyzer.loads if l.node_id != node_id]
            
            self._update_status(f"Carga removida do nó {node_id}")
            self._update_model_view()
            
        except ValueError:
            messagebox.showerror("Erro", "ID do nó inválido.")
    
    def _on_material_change(self, event):
        """Atualiza material selecionado"""
        self.current_material = self.combo_material.get()
        self._update_status(f"Material alterado para: {self.current_material}")
    
    def _on_area_change(self, event):
        """Atualiza área da seção"""
        try:
            self.current_area = float(self.entry_area.get())
        except ValueError:
            pass
    
    def _update_material_properties(self):
        """Atualiza propriedades do material e escala de deformação"""
        try:
            # Atualiza material
            material_name = self.combo_material.get()
            E_gpa = float(self.entry_modulus.get())
            
            if material_name in self.analyzer.materials:
                self.analyzer.materials[material_name].E = E_gpa * 1e9
                self._update_status(f"Propriedades de {material_name} atualizadas: E = {E_gpa} GPa")
            
            # Atualiza escala de deformação
            scale = float(self.entry_deformation_scale.get())
            if scale > 0:
                StructuralAnalyzer.DEFORMATION_SCALE = scale
                self._update_status(f"Escala de deformação atualizada: {scale}x")
            
        except ValueError:
            messagebox.showerror("Erro", "Valor inválido para as propriedades.")
    
    def _run_analysis(self):
        """Executa análise estrutural"""
        if len(self.analyzer.nodes) < 2:
            messagebox.showwarning("Aviso", "É necessário pelo menos 2 nós para análise.")
            return
        
        if len(self.analyzer.elements) < 1:
            messagebox.showwarning("Aviso", "É necessário pelo menos 1 elemento para análise.")
            return
        
        try:
            self._update_status("Executando análise estrutural...")
            self.root.update()
            
            results = self.analyzer.analyze()
            
            if results.success:
                self._update_status("✅ Análise concluída com sucesso!")
                
                # Atualiza visualizações
                self._update_model_view()
                self._update_forces_view()
                self._update_deformed_view()
                
                # GERA RELATÓRIO AUTOMATICAMENTE
                self._generate_report()
                
                # Mostra resumo
                summary = self.analyzer.get_summary()
                if summary:
                    msg = (
                        "ANÁLISE CONCLUÍDA COM SUCESSO!\n\n"
                        f"• Deslocamento máximo: {summary['max_displacement_mm']:.2f} mm\n"
                        f"• Força axial máxima: {summary['max_force_kN']:.2f} kN\n"
                        f"• Tensão máxima: {summary['max_stress_MPa']:.2f} MPa\n"
                        f"• Fator de segurança médio: {summary['avg_safety_factor']:.2f}"
                    )
                    messagebox.showinfo("Resultados da Análise", msg)
                
                # Vai para aba de análise
                self.notebook.select(self.tabs["📊 Análise"])
                
            else:
                messagebox.showerror("Erro na Análise", results.error_message or "Análise falhou.")
                
        except Exception as e:
            messagebox.showerror("Erro na Análise", f"Falha na análise:\n{str(e)}")
            self._update_status("❌ Erro na análise")
    
    def _export_to_excel(self):
        """Exporta todos os dados para Excel"""
        if len(self.analyzer.nodes) == 0:
            messagebox.showwarning("Aviso", "Não há dados para exportar.")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            title="Exportar para Excel"
        )
        
        if filename:
            try:
                self._update_status("Exportando para Excel...")
                self.root.update()
                
                success = self.analyzer.export_to_excel(filename)
                
                if success:
                    self._update_status(f"✅ Dados exportados para: {filename}")
                    messagebox.showinfo("Sucesso", f"Dados exportados com sucesso para:\n{filename}")
                else:
                    messagebox.showerror("Erro", "Falha ao exportar para Excel.")
                    
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao exportar para Excel:\n{str(e)}")
                self._update_status("❌ Erro na exportação")
    
    def _update_model_view(self):
        """Atualiza a visualização da modelagem"""
        self.visualizer.plot_structure(self.ax_model)
        
        # Destaca nó selecionado se estiver no modo criação de barras
        if self.bar_creation_mode and self.selected_node is not None:
            if self.selected_node < len(self.analyzer.nodes):
                node = self.analyzer.nodes[self.selected_node]
                self.ax_model.scatter(node.x, node.y, s=200, color='yellow', 
                                     alpha=0.5, zorder=3, edgecolors='red', linewidth=2)
                self.ax_model.text(node.x, node.y + 0.1, "Selecionado", 
                                  fontsize=10, ha='center', va='bottom',
                                  bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", 
                                          alpha=0.8, edgecolor='red'))
        
        self.canvas_model.draw_idle()
    
    def _update_forces_view(self):
        """Atualiza a visualização de esforços"""
        if not self.analyzer.results or not self.analyzer.results.success:
            self.ax_forces.clear()
            self.ax_forces.set_facecolor('#f8f9fa')
            self.ax_forces.text(0.5, 0.5, "Execute uma análise para ver os esforços", 
                               transform=self.ax_forces.transAxes, ha='center', va='center',
                               fontsize=12, style='italic', color='gray')
            self.ax_forces.set_title("DIAGRAMA DE ESFORÇOS AXIÁIS", fontsize=14, fontweight='bold', pad=20)
            self.canvas_forces.draw_idle()
            return
        
        # Plota estrutura com cores baseadas nos esforços
        self.visualizer.plot_structure(self.ax_forces, show_node_ids=False, show_element_ids=False)
        
        # Adiciona valores de esforços
        for idx, element in enumerate(self.analyzer.elements):
            if idx < len(self.analyzer.results.forces_axial):
                n1 = self.analyzer.nodes[element.node_i]
                n2 = self.analyzer.nodes[element.node_j]
                
                mid_x = (n1.x + n2.x) / 2
                mid_y = (n1.y + n2.y) / 2
                force = self.analyzer.results.forces_axial[idx]
                
                # Cor baseada no sinal da força
                if force > 0:
                    color = 'red'
                elif force < 0:
                    color = 'blue'
                else:
                    color = 'gray'
                
                self.ax_forces.text(mid_x, mid_y, f"{force:+.2f} kN", 
                                   fontsize=9, ha='center', va='center', color=color, fontweight='bold',
                                   bbox=dict(boxstyle="round,pad=0.3", facecolor="white", 
                                           alpha=0.9, edgecolor=color))
        
        self.ax_forces.set_title("DIAGRAMA DE ESFORÇOS AXIÁIS (kN)", 
                                fontsize=14, fontweight='bold', pad=20)
        self.canvas_forces.draw_idle()
    
    def _update_deformed_view(self):
        """Atualiza a visualização da deformada"""
        scale = self.scale_var.get()
        self.scale_label.config(text=f"{scale:.1f}x")
        
        self.visualizer.plot_deformed_structure(self.ax_deformed, scale)
        self.canvas_deformed.draw_idle()
    
    def _generate_report(self):
        """Gera relatório detalhado da análise (agora automático)"""
        self.text_report.delete("1.0", tk.END)
        
        if not self.analyzer.results or not self.analyzer.results.success:
            self.text_report.insert(tk.END, "Execute uma análise para gerar o relatório.\n")
            return
        
        # Cabeçalho
        self.text_report.insert(tk.END, "=" * 80 + "\n")
        self.text_report.insert(tk.END, "RELATÓRIO DE ANÁLISE ESTRUTURAL\n")
        self.text_report.insert(tk.END, "=" * 80 + "\n\n")
        
        # Informações gerais
        now = datetime.now()
        self.text_report.insert(tk.END, f"Data da análise: {now.strftime('%d/%m/%Y %H:%M:%S')}\n")
        self.text_report.insert(tk.END, f"Número de nós: {len(self.analyzer.nodes)}\n")
        self.text_report.insert(tk.END, f"Número de elementos: {len(self.analyzer.elements)}\n")
        self.text_report.insert(tk.END, f"Número de condições de contorno: {len(self.analyzer.constraints)}\n")
        self.text_report.insert(tk.END, f"Número de cargas: {len(self.analyzer.loads)}\n\n")
        
        # Deslocamentos
        self.text_report.insert(tk.END, "DESLOCAMENTOS NODAIS (mm):\n")
        self.text_report.insert(tk.END, "-" * 80 + "\n")
        self.text_report.insert(tk.END, "Nó     Ux (mm)     Uy (mm)     Total (mm)\n")
        self.text_report.insert(tk.END, "-" * 80 + "\n")
        
        max_disp = 0
        max_disp_node = 0
        
        for i, (ux, uy) in enumerate(self.analyzer.results.displacements):
            ux_mm = ux * 1000
            uy_mm = uy * 1000
            total_mm = np.sqrt(ux_mm**2 + uy_mm**2)
            
            if total_mm > max_disp:
                max_disp = total_mm
                max_disp_node = i
            
            self.text_report.insert(tk.END, 
                f"{i:3d}    {ux_mm:>+9.4f}   {uy_mm:>+9.4f}   {total_mm:>9.4f}\n")
        
        self.text_report.insert(tk.END, f"\n→ Deslocamento máximo: {max_disp:.4f} mm (Nó {max_disp_node})\n\n")
        
        # Forças e tensões
        self.text_report.insert(tk.END, "ESFORÇOS E TENSÕES:\n")
        self.text_report.insert(tk.END, "-" * 80 + "\n")
        self.text_report.insert(tk.END, "Elemento   Força (kN)   Tensão (MPa)   Estado\n")
        self.text_report.insert(tk.END, "-" * 80 + "\n")
        
        max_force = 0
        max_force_elem = 0
        max_stress = 0
        max_stress_elem = 0
        
        for i, force in enumerate(self.analyzer.results.forces_axial):
            if i < len(self.analyzer.results.stresses):
                stress_mpa = self.analyzer.results.stresses[i] / 1e6
            else:
                stress_mpa = 0
            
            force_abs = abs(force)
            stress_abs = abs(stress_mpa)
            
            if force_abs > max_force:
                max_force = force_abs
                max_force_elem = i
            
            if stress_abs > max_stress:
                max_stress = stress_abs
                max_stress_elem = i
            
            # Estado do elemento
            if abs(force) < 1e-3:
                state = "NULO"
            elif force > 0:
                state = "TRAÇÃO"
            else:
                state = "COMPRESSÃO"
            
            # Verificação de segurança
            safety = ""
            if i < len(self.analyzer.elements):
                element = self.analyzer.elements[i]
                material = self.analyzer.materials[element.material]
                if material.yield_strength and stress_abs > 0:
                    sf = material.yield_strength / (abs(self.analyzer.results.stresses[i]) + 1e-12)
                    if sf < 1.0:
                        safety = "❌ RUPTURA"
                    elif sf < 1.5:
                        safety = "⚠️ LIMITE"
                    else:
                        safety = "✅ SEGURO"
            
            self.text_report.insert(tk.END, 
                f"{i:6d}   {force:>+10.2f}   {stress_mpa:>11.2f}   {state:12s} {safety}\n")
        
        self.text_report.insert(tk.END, f"\n→ Força axial máxima: {max_force:.2f} kN (Elemento {max_force_elem})\n")
        self.text_report.insert(tk.END, f"→ Tensão máxima: {max_stress:.2f} MPa (Elemento {max_stress_elem})\n\n")
        
        # Reações de apoio
        if self.analyzer.results.reactions:
            self.text_report.insert(tk.END, "REAÇÕES DE APOIO (kN):\n")
            self.text_report.insert(tk.END, "-" * 80 + "\n")
            self.text_report.insert(tk.END, "Nó     Rx (kN)     Ry (kN)     Total (kN)\n")
            self.text_report.insert(tk.END, "-" * 80 + "\n")
            
            total_Rx = 0
            total_Ry = 0
            
            for node_id, reaction in self.analyzer.results.reactions.items():
                Rx = reaction.get('Fx', 0)
                Ry = reaction.get('Fy', 0)
                total = np.sqrt(Rx**2 + Ry**2)
                
                total_Rx += Rx
                total_Ry += Ry
                
                self.text_report.insert(tk.END, 
                    f"{node_id:3d}    {Rx:>+9.2f}   {Ry:>+9.2f}   {total:>9.2f}\n")
            
            self.text_report.insert(tk.END, f"\n→ Soma das reações: Rx = {total_Rx:+.2f} kN, Ry = {total_Ry:+.2f} kN\n")
            
            # Verificação de equilíbrio
            sum_Fx = sum(load.fx for load in self.analyzer.loads)
            sum_Fy = sum(load.fy for load in self.analyzer.loads)
            
            error_x = sum_Fx + total_Rx
            error_y = sum_Fy + total_Ry
            
            self.text_report.insert(tk.END, f"\nVERIFICAÇÃO DE EQUILÍBRIO:\n")
            self.text_report.insert(tk.END, f"  • ΣFx = {sum_Fx:+.2f} + {total_Rx:+.2f} = {error_x:.2e} kN\n")
            self.text_report.insert(tk.END, f"  • ΣFy = {sum_Fy:+.2f} + {total_Ry:+.2f} = {error_y:.2e} kN\n")
            
            if abs(error_x) < 1e-6 and abs(error_y) < 1e-6:
                self.text_report.insert(tk.END, "  ✓ Equilíbrio verificado\n")
            else:
                self.text_report.insert(tk.END, "  ⚠ Pequeno desequilíbrio (erro numérico)\n")
        
        # Resumo
        self.text_report.insert(tk.END, "\n" + "=" * 80 + "\n")
        self.text_report.insert(tk.END, "ANÁLISE CONCLUÍDA COM SUCESSO!\n")
        self.text_report.insert(tk.END, "=" * 80 + "\n")
    
    def _save_model(self):
        """Salva o modelo atual em arquivo"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Salvar Modelo"
        )
        
        if filename:
            try:
                self.analyzer.save_model(filename)
                self._update_status(f"Modelo salvo em: {filename}")
                messagebox.showinfo("Sucesso", f"Modelo salvo com sucesso em:\n{filename}")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao salvar modelo: {str(e)}")
    
    def _load_model(self):
        """Carrega modelo de arquivo"""
        filename = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Carregar Modelo"
        )
        
        if filename:
            try:
                self.analyzer.load_model(filename)
                self._update_status(f"Modelo carregado de: {filename}")
                self._update_model_view()
                messagebox.showinfo("Sucesso", f"Modelo carregado com sucesso de:\n{filename}")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao carregar modelo: {str(e)}")
    
    def _export_report(self):
        """Exporta relatório para arquivo de texto"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            title="Exportar Relatório"
        )
        
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(self.text_report.get("1.0", tk.END))
                self._update_status(f"Relatório exportado para: {filename}")
                messagebox.showinfo("Sucesso", f"Relatório exportado com sucesso para:\n{filename}")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao exportar relatório: {str(e)}")
    
    def _export_figure(self, fig):
        """Exporta figura para arquivo de imagem"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[
                ("PNG files", "*.png"),
                ("PDF files", "*.pdf"),
                ("SVG files", "*.svg"),
                ("All files", "*.*")
            ],
            title="Salvar Figura"
        )
        
        if filename:
            try:
                fig.savefig(filename, dpi=300, bbox_inches='tight', facecolor='#f8f9fa')
                self._update_status(f"Figura salva em: {filename}")
                messagebox.showinfo("Sucesso", f"Figura salva com sucesso em:\n{filename}")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao salvar figura: {str(e)}")
    
    def _clear_all(self):
        """Limpa todos os dados do modelo"""
        if messagebox.askyesno("Confirmar", 
                              "Tem certeza que deseja limpar todo o modelo?\n"
                              "Todos os dados serão perdidos."):
            self.analyzer = StructuralAnalyzer()
            self.visualizer = StructureVisualizer(self.analyzer)
            self.selected_node = None
            self.bar_creation_mode = False
            
            self._update_model_view()
            self._update_forces_view()
            self._update_deformed_view()
            self.text_report.delete("1.0", tk.END)
            
            self._update_status("Modelo limpo com sucesso")
            messagebox.showinfo("Sucesso", "Modelo limpo com sucesso!")
    
    def _update_status(self, message: str):
        """Atualiza a barra de status"""
        self.status_bar.config(text=f" Status: {message}")
    
    def _on_closing(self):
        """Manipula o fechamento da aplicação"""
        if messagebox.askokcancel("Sair", "Deseja realmente sair?"):
            self.root.quit()
            self.root.destroy()
    
    def run(self):
        """Executa a aplicação"""
        self.root.mainloop()

# ============================================================================
# PONTO DE ENTRADA
# ============================================================================

if __name__ == "__main__":
    try:
        app = StructuralAnalysisApp()
        app.run()
    except Exception as e:
        messagebox.showerror("Erro Fatal", f"Ocorreu um erro inesperado:\n{str(e)}")
        raise