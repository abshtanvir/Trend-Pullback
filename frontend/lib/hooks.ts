import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, Config } from "./api";

// --- QUERIES ---

export const useHealth = () => {
    return useQuery({
        queryKey: ["health"],
        queryFn: async () => {
            const { data } = await api.get("/health");
            return data;
        },
        refetchInterval: 10000,
    });
};

export const useConfig = () => {
    return useQuery({
        queryKey: ["config"],
        queryFn: async () => {
            const { data } = await api.get<Config>("/config");
            return data;
        },
    });
};

export const usePositions = () => {
    return useQuery({
        queryKey: ["positions"],
        queryFn: async () => {
            const { data } = await api.get("/positions");
            return data;
        },
        refetchInterval: 5000,
    });
};

export const useTrades = () => {
    return useQuery({
        queryKey: ["trades"],
        queryFn: async () => {
            const { data } = await api.get("/trades");
            return data;
        },
        refetchInterval: 10000,
    });
};

export const useFills = () => {
    return useQuery({
        queryKey: ["fills"],
        queryFn: async () => {
            const { data } = await api.get("/fills");
            return data;
        },
        refetchInterval: 5000,
    });
};
// ... existing hooks ...

export const useBotStatus = () => {
    return useQuery({
        queryKey: ["botStatus"],
        queryFn: async () => {
            const { data } = await api.get("/bot/status");
            return data;
        },
        refetchInterval: 5000,
        // Keep polling even if window is not focused or component unmounted? 
        // No, React Query defaults are good, but we want it to be "fresh"
        staleTime: 2000,
    });
}

// --- MUTATIONS ---

export const useUpdateConfig = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (newConfig: Partial<Config>) => {
            // Backend likely expects full config or partial? 
            // Assuming backend implementation can handle partial or we send full.
            // Based on typical fastAPI pydantic, might need full object or patch.
            // Let's assume we post what we have.
            const { data } = await api.post("/config", newConfig);
            return data;
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["config"] });
        },
    });
};

export const useBotAction = () => {
    return useMutation({
        mutationFn: async (action: "start" | "stop") => {
            const { data } = await api.post(`/bot/${action}`);
            return data;
        }
    })
}
