import java.awt.Color;
import java.io.File;
import java.util.HashMap;
import java.util.Map;
import java.util.Random;

import org.gephi.graph.api.Column;
import org.gephi.graph.api.DirectedGraph;
import org.gephi.graph.api.GraphController;
import org.gephi.graph.api.GraphModel;
import org.gephi.graph.api.Node;
import org.gephi.io.exporter.api.ExportController;
import org.gephi.io.exporter.preview.PNGExporter;
import org.gephi.io.importer.api.Container;
import org.gephi.io.importer.api.EdgeDirectionDefault;
import org.gephi.io.importer.api.ImportController;
import org.gephi.io.processor.plugin.DefaultProcessor;
import org.gephi.layout.plugin.forceAtlas2.ForceAtlas2;
import org.gephi.layout.plugin.forceAtlas2.ForceAtlas2Builder;
import org.gephi.preview.api.PreviewController;
import org.gephi.preview.api.PreviewModel;
import org.gephi.preview.api.PreviewProperty;
import org.gephi.preview.types.EdgeColor;
import org.gephi.project.api.ProjectController;
import org.gephi.project.api.Workspace;
import org.openide.util.Lookup;

/**
 * Figura 2 do relatório, gerada com os módulos do próprio Gephi (sem abrir a interface):
 * rede consolidada, layout ForceAtlas 2, tamanho do vértice proporcional ao PageRank,
 * cor pela comunidade do Label Propagation (as duas maiores em azul e laranja, as demais
 * em cinza) e rótulos nos 8 maiores PageRank.
 *
 * Entrada: saida/analise/consolidado-gephi.gexf (python -m app.resultados).
 * Uso: relatorio/figuras/gerar-figura.sh
 */
public class FiguraGephi {
    public static void main(String[] args) {
        try { gerar(args); System.exit(0); }
        catch (Throwable t) { t.printStackTrace(); System.exit(1); }
    }

    static void gerar(String[] args) throws Exception {
        File entrada = new File(args[0]);
        File saida = new File(args[1]);
        int iteracoes = args.length > 2 ? Integer.parseInt(args[2]) : 2000;

        ProjectController pc = Lookup.getDefault().lookup(ProjectController.class);
        pc.newProject();
        Workspace ws = pc.getCurrentWorkspace();

        ImportController ic = Lookup.getDefault().lookup(ImportController.class);
        Container c = ic.importFile(entrada);
        c.getLoader().setEdgeDefault(EdgeDirectionDefault.DIRECTED);
        ic.process(c, new DefaultProcessor(), ws);

        GraphModel gm = Lookup.getDefault().lookup(GraphController.class).getGraphModel(ws);
        DirectedGraph g = gm.getDirectedGraph();

        Column colPr = gm.getNodeTable().getColumn("pagerank");
        Column colCom = gm.getNodeTable().getColumn("comunidade");

        // tamanho: interpolação linear do PageRank entre 4 e 60 (como o Ranking do Gephi)
        double min = Double.MAX_VALUE, max = -Double.MAX_VALUE;
        for (Node n : g.getNodes()) {
            double v = ((Number) n.getAttribute(colPr)).doubleValue();
            min = Math.min(min, v);
            max = Math.max(max, v);
        }
        // cor: as duas comunidades grandes em destaque, as pequenas em cinza
        Map<String, Color> cores = new HashMap<>();
        cores.put("C0", new Color(0x1f, 0x77, 0xb4));
        cores.put("C1", new Color(0xd6, 0x5f, 0x0e));
        Color cinza = new Color(0xb0, 0xb0, 0xb0);

        Random r = new Random(42); // posições iniciais fixas: a figura é reproduzível
        for (Node n : g.getNodes()) {
            double v = ((Number) n.getAttribute(colPr)).doubleValue();
            n.setSize((float) (3 + 32 * (v - min) / (max - min)));
            n.setColor(cores.getOrDefault((String) n.getAttribute(colCom), cinza));
            n.setX((float) (r.nextDouble() * 2000 - 1000));
            n.setY((float) (r.nextDouble() * 2000 - 1000));
        }

        java.util.List<Node> ordem = new java.util.ArrayList<>(g.getNodes().toCollection());
        ordem.sort((a, b) -> Double.compare(((Number) b.getAttribute(colPr)).doubleValue(),
                                            ((Number) a.getAttribute(colPr)).doubleValue()));
        for (int i = 0; i < ordem.size(); i++) if (i >= 8) ordem.get(i).setLabel("");

        ForceAtlas2 fa = new ForceAtlas2Builder().buildLayout();
        fa.setGraphModel(gm);
        fa.resetPropertiesValues();
        fa.setScalingRatio(10.0);
        fa.setGravity(1.0);
        fa.setStrongGravityMode(true);
        fa.setBarnesHutOptimize(true);
        fa.setThreadsCount(1); // uma thread: o mesmo desenho a cada execução
        fa.setInitialisationSeed(42L);
        fa.setAdjustSizes(false);
        fa.initAlgo();
        for (int i = 0; i < iteracoes && fa.canAlgo(); i++) fa.goAlgo();
        fa.setAdjustSizes(true); // "Prevenir sobreposição" no fim
        for (int i = 0; i < 300 && fa.canAlgo(); i++) fa.goAlgo();
        fa.endAlgo();

        PreviewController prc = Lookup.getDefault().lookup(PreviewController.class);
        prc.refreshPreview(ws);
        PreviewModel pm = prc.getModel(ws);
        pm.getProperties().putValue(PreviewProperty.NODE_BORDER_FIXED, Boolean.TRUE);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT, Boolean.TRUE);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT_MIN, 0.4f);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT_MAX, 4f);
        pm.getProperties().putValue(PreviewProperty.SHOW_NODE_LABELS, Boolean.TRUE);
        pm.getProperties().putValue(PreviewProperty.NODE_BORDER_WIDTH, 0f);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_PROPORTIONAL_SIZE, Boolean.FALSE);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_AVOID_OVERLAP, Boolean.FALSE);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_FONT, new java.awt.Font("SansSerif", java.awt.Font.BOLD, 14));
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_COLOR, new org.gephi.preview.types.DependantOriginalColor(Color.BLACK));
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_OUTLINE_SIZE, 3f);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_OUTLINE_OPACITY, 90f);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_OUTLINE_COLOR, new org.gephi.preview.types.DependantColor(Color.WHITE));
        pm.getProperties().putValue(PreviewProperty.EDGE_CURVED, Boolean.FALSE);
        pm.getProperties().putValue(PreviewProperty.EDGE_THICKNESS, 0.3f);
        pm.getProperties().putValue(PreviewProperty.EDGE_OPACITY, 45f);
        pm.getProperties().putValue(PreviewProperty.EDGE_COLOR, new EdgeColor(EdgeColor.Mode.SOURCE));
        pm.getProperties().putValue(PreviewProperty.ARROW_SIZE, 0f);
        pm.getProperties().putValue(PreviewProperty.BACKGROUND_COLOR, Color.WHITE);

        prc.refreshPreview(ws);
        ExportController ec = Lookup.getDefault().lookup(ExportController.class);
        PNGExporter png = (PNGExporter) ec.getExporter("png");
        png.setWorkspace(ws);
        png.setWidth(2400);
        png.setHeight(2400);
        png.setMargin(4);
        png.setTransparentBackground(false);
        ec.exportFile(saida, png);
    }
}
